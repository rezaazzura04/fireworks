"""Per-product status, the 'delayed' state, migration 003 and the scheduler's next tick. SYNTHETIC data, fake FIRMS transport."""
import sqlite3
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import ConfigError, Settings, load_settings
from app.main import create_app
from app.scheduler import IngestScheduler
from app.status import compute_data_status as st
from tests.conftest import TEST_KEY, make_client_factory, mk_settings

HDR = "latitude,longitude,bright_ti4,acq_date,acq_time,satellite,instrument,confidence,bright_ti5,frp,daynight\n"
K = dict(last_attempt_status="ok", last_success_age_min=5, stale_after_min=360)


def csv_ago(minutes, n=3, sat="N20", conf="n"):
    t = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    return HDR + "".join(f"{-2 - i * 0.01},{113 + i * 0.01},330,{t:%Y-%m-%d},{t:%H%M},{sat},VIIRS,{conf},300,{5 + i},D\n" for i in range(n))


def sources_app(tmp_path, handler, **kw):
    s = replace(mk_settings(tmp_path, sources=("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")), **kw)
    return s, TestClient(create_app(s, make_client_factory(handler)))


# ---------------- delayed state (pure) ----------------
@pytest.mark.parametrize("age,state", [(0, "fresh"), (180, "fresh"), (181, "delayed"), (360, "delayed"), (361, "stale")])
def test_delayed_thresholds(age, state):
    r = st(observation_age_min=age, delayed_after_min=180, **K)
    assert r["state"] == state and r["observation_delayed"] is (state == "delayed") and r["observation_stale"] is (state == "stale")


def test_without_a_delayed_threshold_behaviour_is_unchanged():
    assert st(observation_age_min=300, **K)["state"] == "fresh" and st(observation_age_min=300, **K)["observation_delayed"] is False


def test_failures_and_missing_data_outrank_delayed():
    base = dict(observation_age_min=200, stale_after_min=360, delayed_after_min=180)
    assert st(last_attempt_status="failed", last_success_age_min=5, **base)["state"] == "ingest_failed"
    assert st(last_attempt_status="partial", last_success_age_min=5, **base)["state"] == "degraded"
    assert st(last_attempt_status=None, last_success_age_min=None, **base)["state"] == "never_ingested"
    assert st(last_attempt_status="ok", last_success_age_min=5, observation_age_min=None, stale_after_min=360, delayed_after_min=180)["state"] == "no_data"


def test_delayed_config_validation(monkeypatch):
    for bad in (dict(delayed_after_minutes=0), dict(delayed_after_minutes=400, stale_after_minutes=360)):
        with pytest.raises(ConfigError):
            Settings(**bad).validate()
    assert Settings(delayed_after_minutes=360, stale_after_minutes=360).validate()
    monkeypatch.setenv("DELAYED_AFTER_MINUTES", "90")
    assert load_settings().delayed_after_minutes == 90


def test_delayed_end_to_end_in_health(tmp_path):
    s, c = sources_app(tmp_path, lambda r: httpx.Response(200, text=csv_ago(200)), sources=("VIIRS_NOAA20_NRT",))
    c.post("/api/ingest")
    h = c.get("/api/health").json()
    assert h["data_status"]["state"] == "delayed" and h["observations"]["delayed_after_minutes"] == 180 and h["observations"]["freshness"] == "recent"  # legacy field unchanged


# ---------------- per-source status ----------------
def mixed_handler(state):
    def h(r):
        u = str(r.url)
        if "NOAA20" in u:
            return httpx.Response(200, text=csv_ago(10))
        if "NOAA21" in u:
            return httpx.Response(500) if state["noaa21"] == "down" else httpx.Response(200, text=csv_ago(20, sat="N21"))
        return httpx.Response(200, text="latitude,longitude,acq_date,acq_time,satellite,confidence,frp\n1,2,2026-08-28,0100,N,80,5\n")  # SNPP: wrong confidence format
    return h


def test_each_product_has_its_own_outcome_and_state(tmp_path):
    state = {"noaa21": "down"}
    s, c = sources_app(tmp_path, mixed_handler(state))
    r = c.post("/api/ingest").json()
    assert r["status"] == "partial"
    by = {x["source"]: x for x in c.get("/api/health").json()["sources"]}
    assert list(by) == ["VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT"]          # configured order
    ok = by["VIIRS_NOAA20_NRT"]
    assert (ok["state"], ok["last_attempt_status"], ok["last_rows"]) == ("fresh", "ok", {"fetched": 3, "inserted": 3, "rejected": 0}) and ok["age_minutes"] in (10, 11) and ok["last_error"] is None
    down = by["VIIRS_NOAA21_NRT"]
    assert (down["state"], down["last_attempt_status"], down["latest_acquisition_utc"], down["last_success_at"]) == ("ingest_failed", "failed", None, None) and "500" in down["last_error"]
    rej = by["VIIRS_SNPP_NRT"]
    assert rej["last_attempt_status"] == "failed" and rej["last_rows"]["rejected"] == 1 and "format change" in rej["last_error"]
    assert c.get("/api/health").json()["data_status"]["state"] == "degraded"                # overall: partial source failure
    assert TEST_KEY not in str(c.get("/api/health").json())


def test_a_recovering_source_returns_to_fresh_and_keeps_its_history(tmp_path):
    state = {"noaa21": "down"}
    s, c = sources_app(tmp_path, mixed_handler(state))
    c.post("/api/ingest")
    state["noaa21"] = "up"
    c.post("/api/ingest")
    n21 = next(x for x in c.get("/api/health").json()["sources"] if x["source"] == "VIIRS_NOAA21_NRT")
    assert (n21["state"], n21["last_attempt_status"], n21["last_error"]) == ("fresh", "ok", None) and n21["last_success_at"]
    rows = db.connect(s.db_file).execute("SELECT status FROM ingestion_source_runs WHERE source='VIIRS_NOAA21_NRT' ORDER BY id").fetchall()
    assert [r[0] for r in rows] == ["failed", "ok"]                                          # the failure is not erased


def test_one_stale_product_is_visible_while_the_overall_state_is_fresh(tmp_path):
    """e.g. Suomi NPP stops delivering: its own state turns stale, the overall freshness (newest of all) stays fresh."""
    def h(r):
        return httpx.Response(200, text=csv_ago(2000 if "SNPP" in str(r.url) else 10, sat="N" if "SNPP" in str(r.url) else "N20"))
    s, c = sources_app(tmp_path, h, sources=("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT"))
    c.post("/api/ingest")
    health = c.get("/api/health").json()
    assert {x["source"]: x["state"] for x in health["sources"]} == {"VIIRS_SNPP_NRT": "stale", "VIIRS_NOAA20_NRT": "fresh"}
    assert health["data_status"]["state"] == "fresh"


def test_never_ingested_sources_are_reported_as_such(tmp_path):
    s, c = sources_app(tmp_path, lambda r: httpx.Response(200, text=""))
    assert {x["state"] for x in c.get("/api/health").json()["sources"]} == {"never_ingested"}


def test_source_run_history_is_pruned_to_5000(tmp_path):
    s, c = sources_app(tmp_path, lambda r: httpx.Response(200, text=csv_ago(5)), sources=("VIIRS_NOAA20_NRT",))
    conn = db.connect(s.db_file)
    with db.write_tx(conn):
        conn.executemany("INSERT INTO ingestion_source_runs (run_id,source,finished_at,status) VALUES (0,'old','2026-01-01T00:00:00Z','ok')", [()] * 6000)
    c.post("/api/ingest")
    assert conn.execute("SELECT COUNT(*) c FROM ingestion_source_runs").fetchone()["c"] == 5000
    assert conn.execute("SELECT COUNT(*) c FROM ingestion_source_runs WHERE source='VIIRS_NOAA20_NRT'").fetchone()["c"] == 1  # the newest row survived


# ---------------- migration 003 ----------------
def test_migration_003_is_additive_on_a_database_from_the_previous_phase(tmp_path):
    s = mk_settings(tmp_path)
    conn = sqlite3.connect(s.db_file)
    for f in ("001_init.sql", "002_province.sql"):
        conn.executescript((db.MIGRATIONS_DIR / f).read_text())
    conn.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
    conn.executemany("INSERT INTO schema_migrations VALUES (?)", [("001_init.sql",), ("002_province.sql",)])
    conn.execute("""INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at,province,province_ver)
                    VALUES ('VIIRS_NOAA20_NRT','N20','2026-08-28T01:00:00Z',-1.0,101.0,12.5,'h','x','Riau','v1')""")
    conn.execute("INSERT INTO ingestion_runs (started_at,status,trigger,sources) VALUES ('2026-08-28T00:00:00Z','ok','manual','x')")
    conn.commit(); conn.close()
    c = TestClient(create_app(s))
    it = c.get("/api/observations").json()["items"][0]
    assert (it["frp_mw"], it["province"]) == (12.5, "Riau")                                   # existing data untouched
    assert c.get("/api/health").json()["firms"]["last_attempt_status"] == "ok"                # existing run history untouched
    tables = {r[0] for r in sqlite3.connect(s.db_file).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "ingestion_source_runs" in tables
    applied = [r[0] for r in sqlite3.connect(s.db_file).execute("SELECT name FROM schema_migrations ORDER BY name")]
    assert applied[:3] == ["001_init.sql", "002_province.sql", "003_source_runs.sql"]          # the two old ones are recorded as before, 003 is new
    assert applied == sorted(f.name for f in db.MIGRATIONS_DIR.glob("*.sql"))                  # and every shipped migration has been applied once
    create_app(s)                                                                             # second start: idempotent


# ---------------- scheduler next tick ----------------
def test_scheduler_reports_next_tick_only_while_running(tmp_path):
    s = mk_settings(tmp_path)
    create_app(s)
    sch = IngestScheduler(s, make_client_factory(lambda r: httpx.Response(200, text="")), interval_seconds=600, initial_delay_seconds=120)
    assert sch.status()["next_tick_at"] is None and sch.status()["running"] is False
    sch.start()
    try:
        deadline = time.time() + 3
        while sch.status()["next_tick_at"] is None and time.time() < deadline:
            time.sleep(0.02)
        nxt = datetime.strptime(sch.status()["next_tick_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        assert 100 <= (nxt - datetime.now(timezone.utc)).total_seconds() <= 125 and sch.status()["running"] is True
    finally:
        sch.stop()
    assert sch.status()["next_tick_at"] is None


def test_scheduler_next_tick_moves_forward_after_each_tick(tmp_path):
    """Closes a gap found by mutation testing: next_tick_at must be re-computed after every tick, not only before the first."""
    s = mk_settings(tmp_path)
    create_app(s)
    sch = IngestScheduler(s, make_client_factory(lambda r: httpx.Response(200, text="")), interval_seconds=300, initial_delay_seconds=0)
    sch.start()
    try:
        deadline = time.time() + 5
        while sch.ticks < 1 and time.time() < deadline:
            time.sleep(0.02)
        assert sch.ticks >= 1
        time.sleep(0.05)
        nxt = datetime.strptime(sch.status()["next_tick_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        assert 280 <= (nxt - datetime.now(timezone.utc)).total_seconds() <= 305
    finally:
        sch.stop()


def test_health_exposes_server_time_for_client_clock_correction(tmp_path):
    s, c = sources_app(tmp_path, lambda r: httpx.Response(200, text=""))
    t = datetime.strptime(c.get("/api/health").json()["server_time_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert abs((datetime.now(timezone.utc) - t).total_seconds()) < 5
