"""/api/health must describe ONE database state. SYNTHETIC data, fake FIRMS transport.

The aggregate numbers and the per-product numbers used to be read in different transactions, so an ingest
committing in between could make one response disagree with itself. These tests commit a write from a SECOND
connection exactly between the first and the later queries of the request, which is the only way to make that race
deterministic. (Consistent = all queries of one response saw the same snapshot. It does not mean that the satellite
acquisition time equals the ingest time: those stay separate fields.)"""
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

from app import db
from app.main import create_app
from tests.conftest import make_client_factory, mk_settings
from tests.test_source_status import csv_ago

FMT = "%Y-%m-%dT%H:%M:%SZ"


class HookConn:
    """Delegates to a real connection; runs `hook` once, right after the first aggregate query of the request."""

    def __init__(self, real, hook):
        self._c, self._hook, self._fired = real, hook, False

    def execute(self, sql, *args):
        cur = self._c.execute(sql, *args)
        if not self._fired and "COUNT(*) c FROM observations" in sql:
            self._fired = True
            self._hook()
        return cur

    def __getattr__(self, name):
        return getattr(self._c, name)


def _commit_newer_data(db_file):
    """What a concurrent ingest does: one newer observation plus its per-source run row, committed on its own connection."""
    t = datetime.now(timezone.utc) - timedelta(minutes=5)
    c = sqlite3.connect(db_file, isolation_level=None)
    try:
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT INTO observations (source, satellite, instrument, acq_datetime_utc, latitude, longitude, frp_mw, confidence, daynight, first_ingested_at) "
                  "VALUES ('VIIRS_NOAA20_NRT','N20','VIIRS',?,-9.9,119.9,50,'h','D',?)", (t.strftime(FMT), t.strftime(FMT)))
        c.execute("INSERT INTO ingestion_source_runs (run_id, source, finished_at, status, rows_fetched, rows_inserted, rows_rejected) "
                  "VALUES (9999,'VIIRS_NOAA20_NRT',?, 'ok', 99, 99, 0)", (t.strftime(FMT),))
        c.execute("COMMIT")
    finally:
        c.close()


def test_one_response_never_mixes_two_database_states(tmp_path, monkeypatch):
    s = mk_settings(tmp_path)
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_ago(60)))))
    assert c.post("/api/ingest").status_code == 200
    before = c.get("/api/health").json()
    old_latest, old_count = before["observations"]["latest_acquisition_utc"], before["database"]["observation_count"]

    real_connect = db.connect
    monkeypatch.setattr(db, "connect", lambda f, ms=5000: HookConn(real_connect(f, ms), lambda: _commit_newer_data(f)))
    racing = c.get("/api/health").json()                       # the concurrent commit lands in the middle of THIS request
    monkeypatch.setattr(db, "connect", real_connect)

    src = racing["sources"][0]
    # one snapshot: the aggregate and the per-product view agree with each other...
    assert racing["observations"]["latest_acquisition_utc"] == src["latest_acquisition_utc"]
    assert src["age_minutes"] == racing["observations"]["age_minutes"]
    assert racing["database"]["observation_count"] == old_count
    assert (src["last_rows"] or {}).get("fetched") != 99          # the per-source run row committed mid-request is not visible either
    # ...and the hook really did commit (otherwise this test proves nothing): the NEXT request sees the new state in both places
    after = c.get("/api/health").json()
    assert after["database"]["observation_count"] == old_count + 1
    assert after["observations"]["latest_acquisition_utc"] > old_latest
    assert after["sources"][0]["latest_acquisition_utc"] == after["observations"]["latest_acquisition_utc"]
    assert after["sources"][0]["last_rows"]["fetched"] == 99


def test_health_keeps_its_separate_time_fields(tmp_path):
    """Acquisition time, ingest time, server time and per-source check time are different things and must stay different fields."""
    s = mk_settings(tmp_path)
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_ago(120)))))
    c.post("/api/ingest")
    h = c.get("/api/health").json()
    src = h["sources"][0]
    assert h["observations"]["latest_acquisition_utc"] != h["firms"]["last_successful_ingest_at"]     # satellite time vs our fetch time
    assert h["server_time_utc"] and src["last_attempt_at"] and src["latest_acquisition_utc"]
    assert h["observations"]["age_minutes"] >= 119                                                      # age is measured from acquisition, not from ingest
