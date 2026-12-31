"""In-process ingest scheduler (a daemon thread). It only CALLS run_ingest(); no second ingest path exists.

Why a thread and not APScheduler/Celery/cron: one fixed-interval job that must share the app's config and
its DB-level overlap guard; zero extra dependencies; deterministic to test (tick() is a plain method).
Operational limits (see README): per-process (with N workers you would get N schedulers; the DB 'running'
guard and the 'recent run' skip below keep this safe but wasteful -> run ONE worker, or disable it here and use
`python -m scripts.ingest_once` from cron/Task Scheduler); no catch-up after downtime; an attempt is not proof
that fresh observations arrived.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Callable

from . import db
from .config import Settings
from .firms_client import FirmsClient, scrub
from .ingest import FMT, IngestBusy, run_ingest

log = logging.getLogger("ifi.scheduler")


class IngestScheduler:
    def __init__(self, settings: Settings, make_client: Callable[[Settings], FirmsClient], boundaries=None,
                 interval_seconds: float | None = None, initial_delay_seconds: float | None = None, clock=None):
        self.settings = settings
        self._clock = clock
        self._make_client = make_client
        self._boundaries = boundaries
        self.interval = interval_seconds if interval_seconds is not None else settings.ingest_interval_minutes * 60
        self.initial_delay = settings.scheduler_initial_delay_seconds if initial_delay_seconds is None else initial_delay_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.ticks = 0
        self.last_tick_at: str | None = None
        self.last_result: str | None = None  # ok|partial|failed|skipped_busy|skipped_recent|error
        self.last_error: str | None = None
        self._next_at: float | None = None
        self._lock = threading.Lock()

    # ---- one cycle -------------------------------------------------------------------------
    def tick(self) -> str:
        """Run one cycle. NEVER raises: a failed cycle must not stop later cycles."""
        s = self.settings
        result, err = "error", None
        try:
            conn = db.connect(s.db_file, s.busy_timeout_ms)
            try:
                if self._ran_recently(conn):
                    result = "skipped_recent"  # another worker/process just ingested
                else:
                    client = self._make_client(s)
                    try:
                        result = run_ingest(conn, client, s, trigger="scheduled", boundaries=self._boundaries, clock=self._clock)["status"]
                    finally:
                        client.close()
            finally:
                conn.close()
        except IngestBusy:
            result = "skipped_busy"
        except Exception as exc:  # noqa: BLE001 - deliberate catch-all, message scrubbed
            err = scrub(f"{type(exc).__name__}: {exc}", s.map_key)[:300]
            log.error("scheduled ingest cycle failed: %s", type(exc).__name__)
        with self._lock:
            self.ticks += 1
            self.last_tick_at = datetime.now(timezone.utc).strftime(FMT)
            self.last_result, self.last_error = result, err
        return result

    def _ran_recently(self, conn) -> bool:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=self.interval / 2)).strftime(FMT)
        return bool(conn.execute(
            "SELECT 1 FROM ingestion_runs WHERE finished_at >= ? AND status IN ('ok','partial') LIMIT 1", (cutoff,)).fetchone())

    # ---- thread lifecycle ------------------------------------------------------------------
    def _loop(self) -> None:
        self._next_at = time.time() + self.initial_delay
        if self._stop.wait(self.initial_delay):
            return
        while True:
            self.tick()
            self._next_at = time.time() + self.interval
            if self._stop.wait(self.interval):
                return

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return  # never two loops in one scheduler object
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="ifi-ingest-scheduler", daemon=True)
        self._thread.start()
        log.info("scheduler started: every %.0fs", self.interval)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def status(self) -> dict:
        with self._lock:
            return {"enabled": True, "running": self.running, "interval_minutes": round(self.interval / 60, 2),
                    "ticks": self.ticks, "last_tick_at": self.last_tick_at, "last_result": self.last_result,
                    "last_error": self.last_error, "note": None,
                    "next_tick_at": (datetime.fromtimestamp(self._next_at, timezone.utc).strftime(FMT) if self._next_at and self.running else None)}
