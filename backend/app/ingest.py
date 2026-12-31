"""Manual-trigger ingestion.

A completed run proves the request worked, NOT that fresh data arrived; freshness is always judged from
the newest stored acquisition time.

Concurrency: two guards. (1) in-process threading.Lock - protects threads of ONE worker only.
(2) a DB-level guard: a 'running' row younger than INGEST_LOCK_TTL_MINUTES blocks other runs, which also
covers multiple workers/processes sharing the SQLite file. Limitation: it is TTL-based (no heartbeat), so
a crashed run blocks others until the TTL expires, and a run longer than the TTL could be overlapped.
Network I/O happens OUTSIDE database transactions; each source's rows are written in one atomic transaction.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from .clock import Clock, utcnow
from .config import Settings
from .db import write_tx
from .boundaries import Boundaries
from .firms_client import FirmsClient, FirmsError, parse_csv, scrub

log = logging.getLogger("ifi.ingest")
_lock = threading.Lock()
FMT = "%Y-%m-%dT%H:%M:%SZ"


class IngestBusy(Exception):
    pass


def rejection_ratio(accepted: int, rejected: int) -> float:
    """rejected / (accepted + rejected). Zero rows in total (a valid, empty answer) is 0.0: there is nothing to reject and no division."""
    total = accepted + rejected
    return rejected / total if total else 0.0


def exceeds_reject_threshold(accepted: int, rejected: int, max_ratio: float) -> bool:
    """Quality gate: True when the share of rejected rows is STRICTLY greater than `max_ratio`.
    Exact rational arithmetic (so 3 of 10 against 0.3 is not tipped over by binary floating point); a response with no rejected row, or with no row
    at all, never exceeds. The all-rejected case is decided before this is called (it is a failure, not a partial)."""
    total = accepted + rejected
    if total == 0 or rejected == 0:
        return False
    return Fraction(rejected, total) > Fraction(str(max_ratio))



def _now() -> str:
    return datetime.now(timezone.utc).strftime(FMT)


def _start_run(conn: sqlite3.Connection, settings: Settings, trigger: str) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=settings.ingest_lock_ttl_minutes)).strftime(FMT)
    with write_tx(conn):
        conn.execute(
            "UPDATE ingestion_runs SET status='failed', finished_at=?, error='interrupted: lock TTL expired' "
            "WHERE status='running' AND started_at < ?", (_now(), cutoff),
        )
        if conn.execute("SELECT 1 FROM ingestion_runs WHERE status='running' LIMIT 1").fetchone():
            raise IngestBusy("An ingestion run is already in progress")
        cur = conn.execute(
            "INSERT INTO ingestion_runs (started_at, status, trigger, sources) VALUES (?, 'running', ?, ?)",
            (_now(), trigger, ",".join(settings.sources)),
        )
        return int(cur.lastrowid)


def _record_source(conn, run_id: int, source: str, status: str, fetched: int, inserted: int, rejected: int, error: str | None) -> None:
    """One row per (run, source). Kept small: only the newest 5000 rows are retained."""
    with write_tx(conn):
        conn.execute("""INSERT INTO ingestion_source_runs (run_id, source, finished_at, status, rows_fetched, rows_inserted, rows_rejected, error)
                        VALUES (?,?,?,?,?,?,?,?)""", (run_id, source, _now(), status, fetched, inserted, rejected, (error or None) and error[:400]))
        conn.execute("DELETE FROM ingestion_source_runs WHERE id <= (SELECT MAX(id) FROM ingestion_source_runs) - 5000")


def _finish(conn, run_id, status, fetched, inserted, rejected, error) -> None:
    with write_tx(conn):
        conn.execute(
            """UPDATE ingestion_runs SET finished_at=?, status=?, rows_fetched=?, rows_inserted=?,
               rows_duplicate=?, rows_rejected=?, error=? WHERE id=?""",
            (_now(), status, fetched, inserted, fetched - inserted, rejected, error, run_id),
        )


def run_ingest(conn: sqlite3.Connection, client: FirmsClient, settings: Settings, trigger: str = "manual",
               boundaries: Boundaries | None = None, clock: Clock | None = None) -> dict:
    lock = _lock
    if not lock.acquire(blocking=False):
        raise IngestBusy("An ingestion run is already in progress")
    try:
        run_id = _start_run(conn, settings, trigger)
        fetched = inserted = rejected = ok_any = ok_active = 0
        degraded_sources: list[str] = []
        errors: list[str] = []
        # Products the OPERATOR declared retired are still fetched (late data is kept, NASA's real behaviour stays visible) but they do not
        # decide the run's status: otherwise a product that legitimately stopped delivering would keep every run at 'partial' forever.
        now_dt = (clock or utcnow)()
        retired = {s for s in settings.sources if (r := settings.retire_at(s)) is not None and now_dt >= r}
        active = [s for s in settings.sources if s not in retired]   # may be EMPTY: then nothing is declared active (see below)
        try:
            for src in settings.sources:
                try:
                    body = client.fetch_csv(src, settings.area, settings.day_range)
                    res = parse_csv(body, src)
                except FirmsError as exc:
                    msg = scrub(str(exc), settings.map_key)
                    errors.append(f"{src}{' (retired)' if src in retired else ''}: {msg}")
                    _record_source(conn, run_id, src, "failed", 0, 0, 0, msg)
                    continue
                rejected += res.rejected
                if res.rejected:
                    errors.append(f"{src}{' (retired)' if src in retired else ''}: {res.rejected} rows rejected ({'; '.join(res.rejected_examples)})")
                if not res.rows and res.rejected:
                    errors.append(f"{src}{' (retired)' if src in retired else ''}: every row rejected - probable format change, source counted as failed")
                    _record_source(conn, run_id, src, "failed", 0, 0, res.rejected, "every row rejected - probable format change")
                    continue
                # Quality gate: the valid rows are stored either way (each was validated on its own), but a response in which too many rows were
                # refused is not a clean success: the product is recorded as 'partial' and the run cannot be 'ok'.
                degraded = exceeds_reject_threshold(len(res.rows), res.rejected, settings.max_reject_ratio)
                quality_msg = None
                if degraded:
                    total = len(res.rows) + res.rejected
                    quality_msg = (f"{res.rejected} of {total} rows rejected ({rejection_ratio(len(res.rows), res.rejected):.1%}), above MAX_REJECT_RATIO "
                                   f"{settings.max_reject_ratio:g}: accepted rows were stored, but this response is not fully trustworthy")
                    errors.append(f"{src}{' (retired)' if src in retired else ''}: {quality_msg}")
                    degraded_sources.append(src)
                ok_any += 1
                if not degraded:
                    ok_active += src in active
                fetched += len(res.rows)
                ts = _now()
                # province is derived (point-in-polygon) from the stored coordinates; None + version = outside every polygon
                provs = boundaries.attribute_many([(o.latitude, o.longitude) for o in res.rows]) if boundaries else [None] * len(res.rows)
                pver = boundaries.version if boundaries else None
                with write_tx(conn):  # one atomic transaction per source
                    before = conn.total_changes
                    conn.executemany(
                        """INSERT OR IGNORE INTO observations
                           (source, satellite, instrument, acq_datetime_utc, latitude, longitude, frp_mw,
                            confidence, daynight, bright_ti4, bright_ti5, first_ingested_at, province, province_ver)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        [(o.source, o.satellite, o.instrument, o.acq_datetime_utc, o.latitude, o.longitude,
                          o.frp_mw, o.confidence, o.daynight, o.bright_ti4, o.bright_ti5, ts, pv, pver)
                         for o, pv in zip(res.rows, provs)],
                    )
                    src_inserted = conn.total_changes - before
                    inserted += src_inserted
                _record_source(conn, run_id, src, "partial" if degraded else "ok", len(res.rows), src_inserted, res.rejected, quality_msg)
        except Exception as exc:  # unexpected: never leave the run stuck in 'running'
            _finish(conn, run_id, "failed", fetched, inserted, rejected,
                    scrub(f"unexpected {type(exc).__name__}: {exc}", settings.map_key)[:500])
            log.error("ingest run %s aborted: %s", run_id, type(exc).__name__)
            raise
        if active:
            status = "ok" if ok_active == len(active) else ("partial" if ok_any else "failed")
        else:
            # Every configured product is declared retired. A run can then never be a clean success: nothing is relied upon.
            # (Judging the retired products as if they were required would report `ok` for an empty or ancient response.)
            status = "partial" if ok_any else "failed"
            errors.append("no active product: every configured product is declared retired (SOURCE_RETIREMENTS)")
        _finish(conn, run_id, status, fetched, inserted, rejected, " | ".join(errors) or None)
        log.info("ingest run %s %s: fetched=%d inserted=%d rejected=%d", run_id, status, fetched, inserted, rejected)
        return dict(run_id=run_id, status=status, rows_fetched=fetched, rows_inserted=inserted,
                    rows_duplicate=fetched - inserted, rows_rejected=rejected, errors=errors,
                    active_sources=active, retired_sources=[s for s in settings.sources if s in retired],
                    degraded_sources=degraded_sources, max_reject_ratio=settings.max_reject_ratio)
    finally:
        lock.release()
