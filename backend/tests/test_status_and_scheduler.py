import threading
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, ingest as ingest_mod
from app.config import ConfigError, load_settings
from app.firms_client import FirmsClient
from app.main import create_app
from app.scheduler import IngestScheduler
from app.status import compute_data_status as st
from tests.conftest import TEST_KEY, make_client_factory, mk_settings

K = dict(stale_after_min=360)


# ---------- freshness / status (pure) ----------
@pytest.mark.parametrize("kw,state", [
    (dict(last_attempt_status=None, last_success_age_min=None, observation_age_min=None), "never_ingested"),
    (dict(last_attempt_status="failed", last_success_age_min=None, observation_age_min=None), "ingest_failed"),
    (dict(last_attempt_status="failed", last_success_age_min=30, observation_age_min=10), "ingest_failed"),
    (dict(last_attempt_status="partial", last_success_age_min=5, observation_age_min=10), "degraded"),
    (dict(last_attempt_status="ok", last_success_age_min=5, observation_age_min=None), "no_data"),
    (dict(last_attempt_status="ok", last_success_age_min=5, observation_age_min=361), "stale"),
    (dict(last_attempt_status="ok", last_success_age_min=5, observation_age_min=360), "fresh"),
    (dict(last_attempt_status="ok", last_success_age_min=5, observation_age_min=0), "fresh"),
])
def test_status_states(kw, state):
    assert st(**kw, **K)["state"] == state


def test_stale_observation_with_healthy_ingest_is_not_an_ingest_failure():
    r = st(last_attempt_status="ok", last_success_age_min=3, observation_age_min=500, **K)
    assert r["state"] == "stale" and r["observation_stale"] and not r["ingest_failed"] and not r["ingest_overdue"]


def test_flags_are_independent_of_primary_state():
    r = st(last_attempt_status="failed", last_success_age_min=50, observation_age_min=900, **K)
    assert r["state"] == "ingest_failed" and r["observation_stale"] is True and r["ingest_failed"] is True


def test_overdue_only_when_scheduler_enabled():
    base = dict(last_attempt_status="ok", last_success_age_min=31, observation_age_min=10, **K)
    assert st(**base, scheduler_enabled=True, interval_min=15)["ingest_overdue"] is True
    assert st(**base, scheduler_enabled=False, interval_min=15)["ingest_overdue"] is False
    assert st(**{**base, "last_success_age_min": 30}, scheduler_enabled=True, interval_min=15)["ingest_overdue"] is False


def test_health_reports_data_status_end_to_end(settings, csv_text):
    settings = replace(settings, max_reject_ratio=1.0)   # the shared sample CSV deliberately contains 2 bad rows; this test is not about the quality gate (see test_ingest_quality_gate.py)
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    assert c.get("/api/health").json()["data_status"]["state"] == "never_ingested"
    c.post("/api/ingest")
    h = c.get("/api/health").json()
    assert h["data_status"]["state"] == "stale" and h["observations"]["freshness"] == "stale"  # old synthetic data; legacy field unchanged
    assert h["data_status"]["last_success_age_minutes"] == 0 and h["scheduler"]["enabled"] is False
    bad = TestClient(create_app(replace(settings, database_path=str(settings.db_file) + "2"), make_client_factory(lambda r: httpx.Response(500))))
    bad.post("/api/ingest")
    assert bad.get("/api/health").json()["data_status"]["state"] == "ingest_failed"


# ---------- scheduler ----------
def factory_for(handler):
    return make_client_factory(handler)


def test_tick_runs_shared_ingest_and_records_status(settings, csv_text):
    settings = replace(settings, max_reject_ratio=1.0)   # the shared sample CSV deliberately contains 2 bad rows; this test is not about the quality gate (see test_ingest_quality_gate.py)
    create_app(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)))
    s = IngestScheduler(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)), interval_seconds=600)
    assert s.tick() == "ok"
    conn = db.connect(settings.db_file)
    row = conn.execute("SELECT trigger, status, rows_inserted FROM ingestion_runs").fetchone()
    assert (row["trigger"], row["status"], row["rows_inserted"]) == ("scheduled", "ok", 3)
    assert s.status()["last_result"] == "ok" and s.status()["ticks"] == 1


def test_tick_skips_when_another_process_ingested_recently(settings, csv_text):
    c = TestClient(create_app(settings, factory_for(lambda r: httpx.Response(200, text=csv_text))))
    c.post("/api/ingest")
    s = IngestScheduler(settings, factory_for(lambda r: pytest.fail("must not call NASA")), interval_seconds=600)
    assert s.tick() == "skipped_recent"


def test_tick_skips_when_ingest_running(settings, csv_text, monkeypatch):
    create_app(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)))
    monkeypatch.setattr(ingest_mod, "_lock", threading.Lock())
    conn = db.connect(settings.db_file)
    conn.execute("INSERT INTO ingestion_runs (started_at,status,trigger,sources) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ','now'),'running','manual','x')")
    s = IngestScheduler(settings, factory_for(lambda r: pytest.fail("no call")), interval_seconds=600)
    assert s.tick() == "skipped_busy"


def test_failure_does_not_stop_later_cycles(settings, csv_text):
    settings = replace(settings, max_reject_ratio=1.0)   # the shared sample CSV deliberately contains 2 bad rows; this test is not about the quality gate (see test_ingest_quality_gate.py)
    create_app(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)))
    state = {"mode": "500"}

    def handler(r):
        if state["mode"] == "500":
            return httpx.Response(500)
        if state["mode"] == "boom":
            raise RuntimeError("kaboom " + TEST_KEY)
        return httpx.Response(200, text=csv_text)

    s = IngestScheduler(settings, factory_for(handler), interval_seconds=0.0001)  # tiny interval => never 'recent'
    assert s.tick() == "failed"                        # NASA errors: recorded, no exception
    state["mode"] = "boom"
    assert s.tick() == "failed"                        # unexpected transport exception also contained in ingest
    state["mode"] = "ok"
    assert s.tick() == "ok"                            # next cycle recovers
    conn = db.connect(settings.db_file)
    assert [r["status"] for r in conn.execute("SELECT status FROM ingestion_runs ORDER BY id")] == ["failed", "failed", "ok"]


def test_unexpected_exception_in_tick_is_contained_and_scrubbed(settings, monkeypatch):
    import app.scheduler as sm
    create_app(settings, factory_for(lambda r: httpx.Response(200, text="")))
    monkeypatch.setattr(sm, "run_ingest", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db exploded " + TEST_KEY)))
    s = IngestScheduler(settings, factory_for(lambda r: httpx.Response(200, text="")), interval_seconds=0.0001)
    assert s.tick() == "error"
    assert TEST_KEY not in (s.status()["last_error"] or "") and "RuntimeError" in s.status()["last_error"]
    monkeypatch.undo()


def test_loop_runs_repeatedly_and_stops_cleanly(settings, csv_text):
    create_app(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)))
    s = IngestScheduler(settings, factory_for(lambda r: httpx.Response(200, text=csv_text)), interval_seconds=0.05, initial_delay_seconds=0)
    s.start()
    s.start()  # second start must not create a second loop
    deadline = time.time() + 5
    while s.ticks < 3 and time.time() < deadline:
        time.sleep(0.02)
    s.stop()
    assert s.ticks >= 3 and not s.running
    n = s.ticks
    time.sleep(0.2)
    assert s.ticks == n  # really stopped
    assert sum(1 for t in threading.enumerate() if t.name == "ifi-ingest-scheduler") == 0


def test_app_lifespan_starts_and_stops_scheduler_only_when_enabled(tmp_path, csv_text):
    calls = []

    def handler(r):
        calls.append(1)
        return httpx.Response(200, text=csv_text)

    off = create_app(mk_settings(tmp_path), factory_for(handler))
    assert off.state.scheduler is None
    on_settings = replace(mk_settings(tmp_path, database_path=str(tmp_path / "on.db")), scheduler_enabled=True, scheduler_initial_delay_seconds=0, ingest_interval_minutes=5)
    on = create_app(on_settings, factory_for(handler))
    assert on.state.scheduler is not None and not on.state.scheduler.running  # not started before lifespan
    with TestClient(on) as c:
        deadline = time.time() + 5
        while not calls and time.time() < deadline:
            time.sleep(0.02)
        h = c.get("/api/health").json()
        assert h["scheduler"]["enabled"] and h["scheduler"]["running"] and h["scheduler"]["interval_minutes"] == 5
    assert not on.state.scheduler.running  # stopped on shutdown
    assert calls


def test_enabled_without_key_does_not_start_and_says_why(tmp_path):
    s = replace(mk_settings(tmp_path, map_key=""), scheduler_enabled=True)
    app = create_app(s)
    assert app.state.scheduler is None
    assert "missing" in TestClient(app).get("/api/health").json()["scheduler"]["note"]


# ---------- scheduler config ----------
def test_scheduler_config_validation_and_defaults(monkeypatch):
    assert load_settings().scheduler_enabled is False  # opt-in by default
    monkeypatch.setenv("SCHEDULER_ENABLED", "true")
    monkeypatch.setenv("INGEST_INTERVAL_MINUTES", "20")
    s = load_settings()
    assert s.scheduler_enabled and s.ingest_interval_minutes == 20
    for k, v in (("SCHEDULER_ENABLED", "maybe"), ("INGEST_INTERVAL_MINUTES", "1"), ("INGEST_INTERVAL_MINUTES", "x"), ("EXPORT_MAX_ROWS", "5")):
        monkeypatch.setenv("SCHEDULER_ENABLED", "true"); monkeypatch.setenv("INGEST_INTERVAL_MINUTES", "15")
        monkeypatch.setenv(k, v)
        with pytest.raises(ConfigError):
            load_settings()
