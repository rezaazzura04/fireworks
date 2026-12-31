"""Guards for the measured optimisations. They check query PLANS and RESULT EQUIVALENCE (deterministic), not wall-clock time.
SYNTHETIC data only."""
import random
import sqlite3
from array import array
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.analytics import _percentiles, breakdown
from app.filters import Filters
from app.main import create_app
from tests.conftest import make_client_factory, mk_settings

SYN = Path(__file__).parent / "fixtures" / "SYNTHETIC_provinces.geojson"


def plan(conn, sql, args=()):
    return " | ".join(r[-1] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, args))


@pytest.fixture
def conn(tmp_path):
    s = mk_settings(tmp_path)
    create_app(s)
    return db.connect(s.db_file)


def test_migration_004_creates_the_indexes_and_is_idempotent(tmp_path):
    s = mk_settings(tmp_path)
    c = sqlite3.connect(s.db_file)
    for f in ("001_init.sql", "002_province.sql", "003_source_runs.sql"):     # a database exactly as the previous phase left it
        c.executescript((db.MIGRATIONS_DIR / f).read_text())
    c.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
    c.executemany("INSERT INTO schema_migrations VALUES (?)", [("001_init.sql",), ("002_province.sql",), ("003_source_runs.sql",)])
    c.execute("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at) VALUES ('VIIRS_NOAA20_NRT','N20','2026-08-28T01:00:00Z',-1,101,9.5,'h','x')")
    c.commit(); c.close()
    for _ in range(2):                                                         # second start must be a no-op
        create_app(s)
    idx = {r[1] for r in sqlite3.connect(s.db_file).execute("PRAGMA index_list(observations)")}
    assert {"idx_obs_cover", "idx_obs_pver_null", "idx_obs_time", "idx_obs_province", "idx_obs_sat"} <= idx
    assert sqlite3.connect(s.db_file).execute("SELECT frp_mw FROM observations").fetchone()[0] == 9.5   # data untouched


def test_health_pending_check_uses_the_partial_index_not_the_whole_table(conn):
    # For a partial index SQLite prints "SCAN ... USING INDEX <partial>": it walks the (tiny) index of un-attributed rows only.
    p = plan(conn, "SELECT 1 FROM observations WHERE province_ver IS NULL LIMIT 1")
    assert p == "SCAN observations USING INDEX idx_obs_pver_null"
    full = plan(conn, "SELECT 1 FROM observations WHERE province_ver IS NOT ? LIMIT 1", ("v",))
    assert "idx_obs_pver_null" not in full and full.startswith("SCAN observations")      # the OLD form really was a table scan


def test_summary_aggregate_runs_index_only_on_the_time_window(conn):
    p = plan(conn, """SELECT COUNT(*), SUM(confidence='h'), SUM(frp_mw), SUM(frp_mw IS NULL), MIN(acq_datetime_utc), MAX(acq_datetime_utc),
                      COUNT(DISTINCT province), SUM(province IS NOT NULL), SUM(province IS NULL AND province_ver IS NOT NULL), SUM(province_ver IS NULL)
                      FROM observations WHERE acq_datetime_utc >= ?""", ("2026-01-01T00:00:00Z",))
    assert "COVERING INDEX idx_obs_cover" in p                                 # every column the KPI query touches is in the index


def test_pending_flag_semantics_with_boundaries(tmp_path):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN))
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=""))))
    assert c.get("/api/health").json()["provinces"]["rows_pending"] is False
    raw = db.connect(s.db_file)
    with db.write_tx(raw):
        raw.execute("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,first_ingested_at) VALUES ('VIIRS_NOAA20_NRT','N20','2026-08-28T01:00:00Z',-1,101,'x')")
    assert c.get("/api/health").json()["provinces"]["rows_pending"] is True   # a row that never went through attribution
    create_app(s)                                                              # next start attributes it (startup backfill)
    assert c.get("/api/health").json()["provinces"]["rows_pending"] is False


# ---------------- single-pass percentiles == the old definition ----------------
def old_definition(values, p):
    s = sorted(values)
    return s[int(p * (len(s) - 1))] if s else None


@pytest.mark.parametrize("seed", range(8))
def test_percentiles_match_the_nearest_rank_definition_on_random_data(conn, seed):
    rng = random.Random(seed)
    n = rng.choice([1, 2, 3, 7, 20, 101, 500])
    vals = [round(rng.uniform(0, 100), rng.choice([0, 1, 3])) for _ in range(n)]      # many ties when rounded to integers
    with db.write_tx(conn):
        conn.execute("DELETE FROM observations")
        conn.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,first_ingested_at) VALUES ('s','N20',?,?,?,?,'x')",
                         [(f"2026-08-01T00:{i % 60:02d}:{i // 60:02d}Z", -1.0, 100 + i * 1e-4, v) for i, v in enumerate(vals)] +
                         [("2026-08-02T00:00:00Z", -1.0, 99.0, None)])             # NULL FRP rows must be ignored
    got = _percentiles(conn, "", [], (0.5, 0.95))
    assert got == [old_definition(vals, 0.5), old_definition(vals, 0.95)]


def test_percentiles_empty_and_filtered(conn):
    assert _percentiles(conn, "", [], (0.5, 0.95)) == [None, None]
    with db.write_tx(conn):
        conn.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,first_ingested_at) VALUES ('s',?,?,-1,?,?,'x')",
                         [("N20", "2026-08-01T00:00:00Z", 100.0, 1.0), ("N20", "2026-08-01T00:01:00Z", 100.1, 3.0), ("N21", "2026-08-01T00:02:00Z", 100.2, 100.0)])
    clause, args = Filters(satellite="N20").sql()
    assert _percentiles(conn, clause, args, (0.5, 0.95)) == [1.0, 1.0]           # int(0.5*1)=0, int(0.95*1)=0 -> lower values


def test_peak_day_and_days_with_data_from_one_scan_keep_the_old_tie_rule(conn):
    with db.write_tx(conn):   # WIB days: 08-01 has 2 detections, 08-02 has 2 (tie), 08-03 has 1
        conn.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,first_ingested_at) VALUES ('s','N20',?,-1,?,1.0,'x')",
                         [("2026-08-01T01:00:00Z", 100.0), ("2026-08-01T02:00:00Z", 100.1), ("2026-08-02T01:00:00Z", 100.2), ("2026-08-02T02:00:00Z", 100.3), ("2026-08-03T01:00:00Z", 100.4)])
    b = breakdown(conn, Filters(), "wib")["stats"]
    assert b["days_with_data"] == 3 and b["peak_day"] == {"day": "2026-08-02", "detections": 2}   # tie -> the LATER day (as before)
    empty = breakdown(conn, Filters(satellite="ZZ"), "wib")["stats"]
    assert empty["days_with_data"] == 0 and empty["peak_day"] is None and empty["frp_median_mw"] is None
