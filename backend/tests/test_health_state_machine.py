"""The data-status state machine of /api/health, exercised with a SEEDED database and an INJECTED clock (no test waits for real time),
plus contract checks that the backend, the frontend types/labels and the documentation all name the same states.

State precedence (first match wins):  ingest_failed > never_ingested > degraded > no_data > stale > delayed > fresh.
Thresholds (DELAYED_AFTER_MINUTES=180, STALE_AFTER_MINUTES=360, scheduler interval 15 min) are configurable heuristics, not validated limits."""
import re
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.status import LIFECYCLES, SOURCE_BASES, STATES, compute_data_status, source_basis, source_lifecycle
from tests.conftest import make_client_factory, mk_settings

T0 = datetime(2030, 6, 1, 6, 0, tzinfo=timezone.utc)
FMT = "%Y-%m-%dT%H:%M:%SZ"
N20 = "VIIRS_NOAA20_NRT"
ROOT = Path(__file__).resolve().parents[2]


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def make(tmp_path, clock, **settings_kw):
    s = replace(mk_settings(tmp_path, sources=(N20,)), **settings_kw)
    app = create_app(s, make_client_factory(lambda r: httpx.Response(500)), clock=clock)
    return s, TestClient(app)


def seed(db_file, *, obs_age_min=None, runs=(), now=T0):
    """obs_age_min: acquisition age at `now` (None = no observation). runs: [(minutes_before_now, status)] oldest first."""
    c = sqlite3.connect(db_file, isolation_level=None)
    try:
        if obs_age_min is not None:
            t = (now - timedelta(minutes=obs_age_min)).strftime(FMT)
            c.execute("INSERT INTO observations (source, satellite, instrument, acq_datetime_utc, latitude, longitude, frp_mw, confidence, daynight, first_ingested_at) "
                      "VALUES (?, 'N20', 'VIIRS', ?, -2.0, 113.0, 5, 'n', 'D', ?)", (N20, t, t))
        for ago, status in runs:
            t = (now - timedelta(minutes=ago)).strftime(FMT)
            cur = c.execute("INSERT INTO ingestion_runs (started_at, finished_at, status, trigger, sources, rows_fetched, rows_inserted, error) "
                            "VALUES (?, ?, ?, 'scheduled', ?, 3, 3, ?)", (t, t, status, N20, None if status == "ok" else "synthetic"))
            c.execute("INSERT INTO ingestion_source_runs (run_id, source, finished_at, status, rows_fetched, rows_inserted, rows_rejected, error) "
                      "VALUES (?, ?, ?, ?, 3, 3, 0, ?)", (cur.lastrowid, N20, t, "ok" if status in ("ok", "partial") else "failed", None))
    finally:
        c.close()


def state(c):
    return c.get("/api/health").json()["data_status"]


# ---------------- every state is reachable, with its flags ----------------
def test_fresh_delayed_stale_follow_the_age_of_the_newest_ACQUISITION_not_the_age_of_the_ingest(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=10, runs=[(1, "ok")])                                  # ingest ran a minute ago; newest detection is 10 min old
    assert state(c)["state"] == "fresh"
    for minutes, expect, delayed, stale in [(181 - 10, "delayed", True, False), (361 - 10, "stale", False, True), (179 - 10, "fresh", False, False)]:
        clock.now = T0 + timedelta(minutes=minutes)                                    # time passes; NOTHING new is ingested
        d = state(c)
        assert (d["state"], d["observation_delayed"], d["observation_stale"]) == (expect, delayed, stale), minutes
    h = c.get("/api/health").json()
    assert h["observations"]["age_minutes"] == 179 and h["firms"]["last_successful_ingest_at"] != h["observations"]["latest_acquisition_utc"]


def test_exact_threshold_edges(tmp_path):
    """delayed starts strictly after DELAYED_AFTER (180); stale starts strictly after STALE_AFTER (360)."""
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=0, runs=[(0, "ok")])
    for age, expect in [(180, "fresh"), (181, "delayed"), (360, "delayed"), (361, "stale")]:
        clock.now = T0 + timedelta(minutes=age)
        assert state(c)["state"] == expect, age


def test_no_observations_and_never_ingested(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    d = state(c)
    assert d["state"] == "never_ingested" and d["never_succeeded"] is True            # empty database, nothing ever ran
    seed(s.db_file, runs=[(5, "ok")])                                                  # ingest works, but nothing was stored
    assert state(c)["state"] == "no_data"


def test_degraded_and_failed_and_their_precedence_over_staleness(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=500, runs=[(30, "ok")])                                # stale data, healthy ingest
    assert state(c)["state"] == "stale"
    seed(s.db_file, runs=[(20, "partial")])                                            # a newer run that only partly worked
    assert state(c)["state"] == "degraded"                                             # degraded outranks stale
    seed(s.db_file, runs=[(10, "failed")])
    d = state(c)
    assert d["state"] == "ingest_failed" and d["ingest_failed"] is True                # failed outranks everything below it
    seed(s.db_file, runs=[(1, "ok")])                                                  # recovery: the next run succeeds
    assert state(c)["state"] == "stale"


def test_never_ingested_outranks_data_that_happens_to_exist(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=5)                                                     # a detection is stored but no ingest run is recorded
    assert state(c)["state"] == "never_ingested"


# ---------------- scheduler / overdue ----------------
def test_ingest_overdue_only_when_the_scheduler_is_enabled_and_two_intervals_have_passed(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock, scheduler_enabled=True, scheduler_initial_delay_seconds=3600)   # enabled, but its thread is never started here
    seed(s.db_file, obs_age_min=5, runs=[(1, "ok")])
    h = c.get("/api/health").json()
    assert h["scheduler"]["enabled"] is True and h["data_status"]["ingest_overdue"] is False
    clock.now = T0 + timedelta(minutes=31)                                            # > 2 x 15 min since the last success
    assert state(c)["ingest_overdue"] is True
    s2, c2 = make(tmp_path / "off", clock)                                             # scheduler disabled: "overdue" has no meaning
    seed(s2.db_file, obs_age_min=5, runs=[(1, "ok")])
    assert state(c2)["ingest_overdue"] is False and c2.get("/api/health").json()["scheduler"]["enabled"] is False


# ---------------- time semantics ----------------
def test_one_reading_of_now_per_response_and_utc_everywhere(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=42, runs=[(7, "ok")])
    h = c.get("/api/health").json()
    assert h["server_time_utc"] == T0.strftime(FMT)
    assert h["observations"]["age_minutes"] == 42 and h["sources"][0]["age_minutes"] == 42   # identical: both derive from the same instant
    assert h["data_status"]["last_success_age_minutes"] == 7
    for key in ("latest_acquisition_utc",):
        assert h["observations"][key].endswith("Z") and h["sources"][0][key].endswith("Z")
    assert h["firms"]["last_attempt_at"].endswith("Z") and h["sources"][0]["last_attempt_at"].endswith("Z")


def test_a_recent_health_response_never_makes_old_satellite_data_look_fresh(tmp_path):
    clock = Clock(T0)
    s, c = make(tmp_path, clock)
    seed(s.db_file, obs_age_min=2000, runs=[(0, "ok")])                                # ingest just ran, the satellite data is ~33 h old
    h = c.get("/api/health").json()
    assert h["data_status"]["state"] == "stale" and h["observations"]["freshness"] == "stale" and h["data_status"]["last_success_age_minutes"] == 0


# ---------------- pure functions ----------------
def test_every_state_in_STATES_is_produced_by_the_pure_function():
    base = dict(last_attempt_status="ok", last_success_age_min=1, observation_age_min=10, stale_after_min=360, delayed_after_min=180)
    cases = {
        "ingest_failed": dict(last_attempt_status="failed"),
        "never_ingested": dict(last_success_age_min=None, last_attempt_status=None),
        "degraded": dict(last_attempt_status="partial"),
        "no_data": dict(observation_age_min=None),
        "stale": dict(observation_age_min=400),
        "delayed": dict(observation_age_min=200),
        "fresh": dict(),
    }
    assert set(cases) == set(STATES)
    assert [compute_data_status(**{**base, **kw})["state"] for kw in cases.values()] == list(cases)
    assert list(STATES) == ["ingest_failed", "never_ingested", "degraded", "no_data", "stale", "delayed", "fresh"]     # = documented precedence order


@pytest.mark.parametrize("sources,expect", [
    ([], "no_sources_configured"),
    ([{"lifecycle": "retired", "last_attempt_status": "ok"}], "all_retired"),
    ([{"lifecycle": "active", "last_attempt_status": None}, {"lifecycle": "retiring", "last_attempt_status": None}], "not_attempted"),
    ([{"lifecycle": "active", "last_attempt_status": "ok"}, {"lifecycle": "retired", "last_attempt_status": "failed"}], "active_ok"),
    ([{"lifecycle": "active", "last_attempt_status": "ok"}, {"lifecycle": "active", "last_attempt_status": "failed"}], "active_partial"),
    ([{"lifecycle": "active", "last_attempt_status": "ok"}, {"lifecycle": "active", "last_attempt_status": None}], "active_partial"),
    ([{"lifecycle": "active", "last_attempt_status": "failed"}, {"lifecycle": "retired", "last_attempt_status": "ok"}], "active_failed"),
])
def test_source_basis_pure_function(sources, expect):
    assert source_basis(sources) == expect


def test_every_documented_basis_and_lifecycle_value_is_reachable():
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    assert {source_lifecycle(None, now)["lifecycle"], source_lifecycle(now + timedelta(1), now)["lifecycle"], source_lifecycle(now, now)["lifecycle"]} == set(LIFECYCLES)
    assert len(SOURCE_BASES) == len(set(SOURCE_BASES)) == 6


# ---------------- contract: backend <-> frontend <-> documentation ----------------
def ts_union(text, name):
    m = re.search(rf"export type {name} =([^;]+);", text)
    assert m, name
    return set(re.findall(r'"([a-z_]+)"', m.group(1)))


def test_frontend_types_match_the_backend_vocabulary():
    ts = (ROOT / "frontend/src/api/health.ts").read_text()
    assert ts_union(ts, "DataState") == set(STATES)
    assert ts_union(ts, "SourceLifecycle") == set(LIFECYCLES)
    assert ts_union(ts, "SourceBasis") == set(SOURCE_BASES)


def test_every_state_has_a_label_a_tone_and_a_help_text_in_the_frontend():
    labels = (ROOT / "frontend/src/statusLabels.ts").read_text()
    for table in ("STATE_LABEL", "STATE_TONE", "STATE_HELP"):
        body = re.search(rf"export const {table}[^=]*= \{{(.*?)\n\}};", labels, re.S).group(1)
        assert set(re.findall(r"\b([a-z_]+):", body)) >= set(STATES), table


def test_the_readme_documents_every_state_lifecycle_and_basis_value():
    readme = (ROOT / "README.md").read_text()
    for word in (*STATES, *LIFECYCLES, *SOURCE_BASES):
        assert f"`{word}`" in readme, f"README does not document `{word}`"
