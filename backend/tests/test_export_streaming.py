"""CSV export is produced incrementally. Proven (a) on the generator itself, (b) at the ASGI layer, independent of how any
HTTP test client chooses to buffer. SYNTHETIC rows only."""
import csv
import io
import math
import sqlite3

import httpx
import pytest

from app import db, exporter
from app.exporter import CHUNK, stream_csv
from app.main import create_app
from tests.asgi_helpers import asgi_get
from tests.conftest import make_client_factory, mk_settings


def seed(conn, n, satellite="N20", start=0):
    with db.write_tx(conn):
        conn.executemany(
            "INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at) "
            "VALUES ('VIIRS_NOAA20_NRT',?,?,-2.0,?,1.0,'n','x')",
            [(satellite, f"2026-08-{1 + i // 1440:02d}T{(i % 1440) // 60:02d}:{i % 60:02d}:00Z", 100 + i * 1e-5) for i in range(start, start + n)])


def make_app(tmp_path, **kw):
    from dataclasses import replace
    s = replace(mk_settings(tmp_path), **kw)
    return s, create_app(s, make_client_factory(lambda r: httpx.Response(200, text="")))


def rows_of(chunks):
    return list(csv.reader(io.StringIO(b"".join(chunks).decode("utf-8-sig"))))


class SpyCursor:
    def __init__(self, cur, log):
        self._cur, self._log = cur, log

    def fetchmany(self, n):
        self._log.append(n)
        return self._cur.fetchmany(n)

    def __getattr__(self, name):  # anything that would load everything at once is a test failure
        raise AssertionError(f"export must only use fetchmany(), but used cursor.{name}")


class SpyConn:
    def __init__(self, conn, log):
        self._c, self._log = conn, log

    def execute(self, sql, *a):
        cur = self._c.execute(sql, *a)
        return SpyCursor(cur, self._log) if "FROM observations" in sql and "ORDER BY" in sql else cur

    def close(self):
        self._c.close()


# ---------------------------- (a) the generator itself ----------------------------
def test_generator_reads_lazily_in_bounded_chunks(tmp_path, monkeypatch):
    s, _ = make_app(tmp_path)
    conn = db.connect(s.db_file)
    n, size = 1050, 100
    seed(conn, n)
    monkeypatch.setattr(exporter, "CHUNK", size)
    log: list[int] = []
    real = db.connect
    monkeypatch.setattr(exporter.db, "connect", lambda *a, **k: SpyConn(real(*a, **k), log))
    gen = stream_csv(s.db_file, 1000, "", [], "acq_datetime_utc ASC, id DESC", 10**9, n, {}, False)
    bom, header = next(gen), next(gen)
    assert bom == b"\xef\xbb\xbf" and header.startswith(b"acq_datetime_utc,")
    assert log == []                                  # nothing has been read from the table yet: the header is sent first
    first = next(gen)
    assert first.count(b"\r\n") == size and log == [size]   # exactly one bounded read per yielded chunk
    rest = list(gen)
    assert len(rest) == math.ceil(n / size) - 1
    assert set(log) == {size} and len(log) == math.ceil(n / size) + 1   # +1 = the final empty fetch that ends the loop
    assert sum(c.count(b"\r\n") for c in [first, *rest]) == n          # every row exactly once


def test_generator_pin_is_what_excludes_later_rows(tmp_path):
    """Control experiment: rows committed after the snapshot id are excluded ONLY because of the max_id pin."""
    s, _ = make_app(tmp_path)
    conn = db.connect(s.db_file)
    seed(conn, 12000)
    snap = conn.execute("SELECT MAX(id) m FROM observations").fetchone()["m"]
    seed(conn, 40, satellite="NEW", start=20000)          # committed after the snapshot was taken
    pinned = rows_of([b"".join(stream_csv(s.db_file, 1000, "", [], "id ASC", snap, 12000, {}, False))])
    assert len(pinned) - 1 == 12000 and all(r[6] == "N20" for r in pinned[1:])
    unpinned = rows_of([b"".join(stream_csv(s.db_file, 1000, "", [], "id ASC", 10**9, 12040, {}, False))])
    assert len(unpinned) - 1 == 12040 and sum(r[6] == "NEW" for r in unpinned[1:]) == 40


def test_generator_snapshot_holds_while_rows_arrive_between_chunks(tmp_path):
    s, _ = make_app(tmp_path)
    conn, other = db.connect(s.db_file), db.connect(s.db_file)
    seed(conn, 10017)
    snap = conn.execute("SELECT MAX(id) m FROM observations").fetchone()["m"]
    gen = stream_csv(s.db_file, 1000, "", [], "id ASC", snap, 10017, {}, False)
    chunks = [next(gen), next(gen), next(gen)]           # BOM, header, first 5000 rows
    seed(other, 25, satellite="NEW", start=30000)        # commits while the stream is open
    chunks += list(gen)
    parsed = rows_of(chunks)
    assert len(parsed) - 1 == 10017 and not any(r[6] == "NEW" for r in parsed[1:])


# ---------------------------- (b) ASGI layer: what the server really sends ----------------------------
def test_large_export_streams_in_chunks(tmp_path):
    """Same intent as the old TestClient-based test, but client-independent: the endpoint sends several bounded body
    messages (BOM, header, 5000-row chunks) and the row count matches X-Export-Row-Count."""
    s, app = make_app(tmp_path)
    n = CHUNK * 2 + 17
    seed(db.connect(s.db_file), n)
    status, headers, bodies = asgi_get(app, "/api/observations/export.csv", "sort=time&order=asc")
    assert status == 200 and "content-length" not in headers      # streamed, not buffered into one sized response
    assert headers["x-export-row-count"] == str(n) and headers["content-type"].startswith("text/csv")
    per_message = [b.count(b"\r\n") for b in bodies]
    assert max(per_message) <= CHUNK                                # no message carries more than one bounded chunk
    assert len([c for c in per_message if c > 1]) >= 3              # 5000 + 5000 + 17 rows arrive as separate messages
    assert sum(per_message) - 1 == n                                # minus the header line
    assert bodies[0] == b"\xef\xbb\xbf" and bodies[-1] == b""
    parsed = rows_of(bodies)
    assert len(parsed) - 1 == n and len({tuple(r[:5]) for r in parsed[1:]}) == n   # every row once, none duplicated


def test_snapshot_end_to_end_when_rows_arrive_during_the_download(tmp_path):
    s, app = make_app(tmp_path)
    n = CHUNK * 2 + 17
    seed(db.connect(s.db_file), n)
    late = db.connect(s.db_file)
    fired = []

    def on_body(index, msg):
        if index == 3 and not fired:                  # the first 5000-row chunk has just been sent
            seed(late, 30, satellite="NEW", start=40000)
            fired.append(True)

    status, headers, bodies = asgi_get(app, "/api/observations/export.csv", "", on_body)
    parsed = rows_of(bodies)
    assert fired and status == 200
    assert len(parsed) - 1 == n == int(headers["x-export-row-count"]) and not any(r[6] == "NEW" for r in parsed[1:])
    assert asgi_get(app, "/api/observations/export.csv")[1]["x-export-row-count"] == str(n + 30)  # the next export does include them


def test_export_row_limit_boundary_is_exact_and_counts_the_filtered_set(tmp_path):
    s, app = make_app(tmp_path, export_max_rows=1000)
    conn = db.connect(s.db_file)
    seed(conn, 1000)
    status, headers, bodies = asgi_get(app, "/api/observations/export.csv")
    assert status == 200 and headers["x-export-row-count"] == "1000" and len(rows_of(bodies)) - 1 == 1000   # exactly at the limit: allowed
    seed(conn, 1, satellite="OTHER", start=5000)
    status, headers, bodies = asgi_get(app, "/api/observations/export.csv")
    assert status == 413 and "content-disposition" not in headers and b"EXPORT_MAX_ROWS=1000" in b"".join(bodies)  # limit+1: refused before streaming
    status, headers, bodies = asgi_get(app, "/api/observations/export.csv", "satellite=N20")
    assert status == 200 and len(rows_of(bodies)) - 1 == 1000                                                    # the limit applies to the FILTERED rows
    status, _, bodies = asgi_get(app, "/api/observations/export.csv", "satellite=OTHER")
    assert status == 200 and len(rows_of(bodies)) - 1 == 1


def test_export_empty_result_is_header_only_and_still_streamed_correctly(tmp_path):
    s, app = make_app(tmp_path)
    status, headers, bodies = asgi_get(app, "/api/observations/export.csv", "satellite=NONE")
    assert status == 200 and headers["x-export-row-count"] == "0" and len(rows_of(bodies)) == 1
