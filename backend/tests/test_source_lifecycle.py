"""Product lifecycle (operator-declared retirement) and how every kind of FIRMS response is classified.
SYNTHETIC data, fake FIRMS transport. Nothing here claims to know what NASA returns for a discontinued product:
it pins what THIS application does for each possible answer, so the behaviour is predictable once real evidence exists."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import ConfigError, Settings, load_settings
from app.main import create_app
from app.status import compute_data_status as st, source_lifecycle
from tests.conftest import make_client_factory, mk_settings
from tests.test_source_status import HDR, csv_ago

SNPP, N20 = "VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT"
PAST, FUTURE = "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z"


# ---------------- configuration ----------------
def test_nothing_is_declared_retired_by_default():
    s = Settings()
    assert s.source_retirements == () and s.retire_at(SNPP) is None


def test_retirement_is_parsed_from_the_environment(monkeypatch):
    monkeypatch.setenv("SOURCE_RETIREMENTS", f"{SNPP}=2026-11-02T13:00:00Z")
    s = load_settings()
    assert s.source_retirements == ((SNPP, "2026-11-02T13:00:00Z"),)
    assert s.retire_at(SNPP) == datetime(2026, 11, 2, 13, 0, tzinfo=timezone.utc) and s.retire_at(N20) is None


@pytest.mark.parametrize("raw", ["VIIRS_SNPP_NRT", "VIIRS_SNPP_NRT=", "NOPE_NRT=2026-11-02T13:00:00Z", f"{SNPP}=2026-11-02",
                                  f"{SNPP}=2026-11-02T13:00:00+07:00", f"{SNPP}=2026-13-45T25:61:61Z", f"{SNPP}=2026-1-2T3:4:5Z",   # last: strptime accepts it, only the strict shape check refuses it
                                  
                                  f"{SNPP}=2026-11-02T13:00:00Z,{SNPP}=2026-11-03T13:00:00Z"])
def test_malformed_retirements_are_rejected_loudly(monkeypatch, raw):
    monkeypatch.setenv("SOURCE_RETIREMENTS", raw)
    with pytest.raises(ConfigError):
        load_settings()


# ---------------- pure functions ----------------
def test_source_lifecycle_has_three_states_from_config_only():
    now = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
    at = datetime(2026, 11, 2, 13, 0, tzinfo=timezone.utc)
    assert source_lifecycle(None, now) == {"lifecycle": "active", "retire_at_utc": None}
    assert source_lifecycle(at, now) == {"lifecycle": "retiring", "retire_at_utc": "2026-11-02T13:00:00Z"}
    assert source_lifecycle(at, at)["lifecycle"] == "retired"                                  # at the declared instant
    assert source_lifecycle(at, at + timedelta(seconds=1))["lifecycle"] == "retired"


@pytest.mark.parametrize("age,state", [(None, "no_data"), (10, "fresh"), (200, "delayed"), (400, "stale")])
def test_retired_state_depends_only_on_the_age_of_stored_data(age, state):
    r = st(last_attempt_status="failed", last_success_age_min=None, observation_age_min=age, stale_after_min=360,
           delayed_after_min=180, ingest_matters=False)
    assert r["state"] == state                                                                  # a failed fetch is NOT an app fault for a retired product


def test_ingest_matters_defaults_to_true_so_old_behaviour_is_unchanged():
    assert st(last_attempt_status="failed", last_success_age_min=5, observation_age_min=1, stale_after_min=360)["state"] == "ingest_failed"


# ---------------- response classification (two products: SNPP under test, NOAA-20 always healthy) ----------------
def respond(snpp):
    """snpp: callable(request) -> httpx.Response for the SNPP URL; NOAA-20 always returns fresh synthetic rows."""
    def h(request):
        if SNPP in request.url.path:
            return snpp(request)
        return httpx.Response(200, text=csv_ago(30, sat="N20"))
    return h


def app_with(tmp_path, snpp, retirements=()):
    s = replace(mk_settings(tmp_path, sources=(SNPP, N20), max_retries=0), source_retirements=tuple(retirements))
    return s, TestClient(create_app(s, make_client_factory(respond(snpp))))


def timeout(request):
    raise httpx.ConnectTimeout("synthetic timeout")


BAD = {
    "empty body": lambda r: httpx.Response(200, text=""),
    "whitespace only": lambda r: httpx.Response(200, text="  \n \r\n\t\n"),
    "plain-text message": lambda r: httpx.Response(200, text="Product not available"),
    "invalid-key text": lambda r: httpx.Response(200, text="Invalid MAP_KEY."),
    "HTTP 404": lambda r: httpx.Response(404, text="not found"),
    "HTTP 500": lambda r: httpx.Response(500, text="boom"),
    "HTTP 429": lambda r: httpx.Response(429, text="slow down"),
    "HTTP 403": lambda r: httpx.Response(403, text="no"),
    "timeout": timeout,
}


def src(health, name):
    return next(x for x in health["sources"] if x["source"] == name)


@pytest.mark.parametrize("name", list(BAD))
def test_an_undeclared_product_that_fails_degrades_the_run_exactly_as_before(tmp_path, name):
    s, c = app_with(tmp_path, BAD[name])
    body = c.post("/api/ingest").json()
    assert body["status"] == "partial"
    h = c.get("/api/health").json()
    assert src(h, SNPP)["state"] == "ingest_failed" and src(h, SNPP)["lifecycle"] == "active"
    assert src(h, N20)["state"] == "fresh" and h["data_status"]["state"] == "degraded"


@pytest.mark.parametrize("name", list(BAD))
def test_a_product_declared_retired_that_fails_no_longer_degrades_the_run(tmp_path, name):
    s, c = app_with(tmp_path, BAD[name], [(SNPP, PAST)])
    body = c.post("/api/ingest").json()
    assert body["status"] == "ok"                                                               # judged on the products that are not retired
    assert any(f"{SNPP} (retired)" in e for e in body["errors"])                                 # ...but the failure stays visible and tagged
    h = c.get("/api/health").json()
    r = src(h, SNPP)
    assert r["lifecycle"] == "retired" and r["retire_at_utc"] == PAST
    assert r["last_attempt_status"] == "failed" and r["last_error"]                              # the facts are not hidden
    assert r["state"] == "no_data"                                                              # nothing stored for it; not 'ingest_failed'
    assert h["data_status"]["state"] == "fresh"                                                 # overall status follows the healthy product


def test_header_only_csv_is_a_successful_fetch_with_zero_rows(tmp_path):
    s, c = app_with(tmp_path, lambda r: httpx.Response(200, text=HDR))
    body = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert body["status"] == "ok" and src(h, SNPP)["last_attempt_status"] == "ok" and src(h, SNPP)["last_rows"] == {"fetched": 0, "inserted": 0, "rejected": 0}
    assert h["data_status"]["state"] == "fresh"


def test_active_product_without_new_data_ages_into_delayed_then_stale_not_failed(tmp_path):
    s, c = app_with(tmp_path, lambda r: httpx.Response(200, text=csv_ago(250, sat="NPP")))
    c.post("/api/ingest")
    h = c.get("/api/health").json()
    assert src(h, SNPP)["state"] == "delayed" and src(h, SNPP)["last_attempt_status"] == "ok"
    s2, c2 = app_with(tmp_path / "b", lambda r: httpx.Response(200, text=csv_ago(500, sat="NPP")))
    c2.post("/api/ingest")
    assert src(c2.get("/api/health").json(), SNPP)["state"] == "stale"


def test_a_future_retirement_is_labelled_but_failures_still_count(tmp_path):
    s, c = app_with(tmp_path, BAD["empty body"], [(SNPP, FUTURE)])
    assert c.post("/api/ingest").json()["status"] == "partial"
    r = src(c.get("/api/health").json(), SNPP)
    assert r["lifecycle"] == "retiring" and r["retire_at_utc"] == FUTURE and r["state"] == "ingest_failed"


def test_a_retired_product_that_still_delivers_is_ingested_normally(tmp_path):
    """Declaring retirement must never throw data away: if NASA keeps serving the product, the rows are stored."""
    s, c = app_with(tmp_path, lambda r: httpx.Response(200, text=csv_ago(20, sat="NPP")), [(SNPP, PAST)])
    body = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert body["status"] == "ok" and body["rows_inserted"] > 3
    assert src(h, SNPP)["lifecycle"] == "retired" and src(h, SNPP)["state"] == "fresh" and src(h, SNPP)["last_rows"]["inserted"] > 0


def test_history_of_a_retired_product_is_preserved(tmp_path):
    flag = {"ok": True}
    def snpp(r):
        return httpx.Response(200, text=csv_ago(40, sat="NPP")) if flag["ok"] else httpx.Response(200, text="")
    s, c = app_with(tmp_path, snpp, [(SNPP, PAST)])
    c.post("/api/ingest")
    before = c.get("/api/observations", params={"limit": 1000}).json()["total"]
    flag["ok"] = False
    c.post("/api/ingest")
    after = c.get("/api/observations", params={"limit": 1000}).json()["total"]
    assert after >= before and any(i["source"] == SNPP for i in c.get("/api/observations", params={"limit": 1000}).json()["items"])
    assert src(c.get("/api/health").json(), SNPP)["last_attempt_status"] == "failed"            # the empty answer did not erase anything


def test_a_failing_product_recovers_on_its_own(tmp_path):
    flag = {"ok": False}
    def snpp(r):
        return httpx.Response(200, text=csv_ago(15, sat="NPP")) if flag["ok"] else httpx.Response(200, text="")
    s, c = app_with(tmp_path, snpp)
    assert c.post("/api/ingest").json()["status"] == "partial"
    flag["ok"] = True
    assert c.post("/api/ingest").json()["status"] == "ok"
    h = c.get("/api/health").json()
    assert src(h, SNPP)["state"] == "fresh" and h["data_status"]["state"] == "fresh"


def test_when_every_configured_product_is_declared_retired_they_are_all_still_judged(tmp_path):
    """Falling back to 'judge everything' keeps the status honest instead of reporting ok with nothing working."""
    s = replace(mk_settings(tmp_path, sources=(SNPP,), max_retries=0), source_retirements=((SNPP, PAST),))
    c = TestClient(create_app(s, make_client_factory(BAD["empty body"])))
    assert c.post("/api/ingest").json()["status"] == "failed"


def test_health_always_reports_a_lifecycle_for_every_product(tmp_path):
    s, c = app_with(tmp_path, lambda r: httpx.Response(200, text=csv_ago(20, sat="NPP")))
    h = c.get("/api/health").json()
    assert [x["lifecycle"] for x in h["sources"]] == ["active", "active"] and all(x["retire_at_utc"] is None for x in h["sources"])
