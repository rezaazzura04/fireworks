"""Retirement semantics, including the case where EVERY configured product is declared retired.
SYNTHETIC data, fake FIRMS transport, injected clock (no test waits for real time).

Rule: the run-level result is judged on the ACTIVE products only (active = not retired at the clock's "now"). If there is no active product the run is
never `ok` (nothing is relied upon): `partial` when some retired product still answered, `failed` when none did, and the run says so in its errors.
Retired-product failures never degrade a run that has active products, but always stay visible in that product's own row."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings
from app.main import create_app
from tests.conftest import make_client_factory, mk_settings
from tests.test_source_lifecycle import BAD, SNPP, N20, src
from tests.test_source_status import HDR, csv_ago

AT = datetime(2030, 1, 1, 13, 0, tzinfo=timezone.utc)          # the declared retirement moment used by the boundary tests
AT_S = "2030-01-01T13:00:00Z"
PAST, FUTURE = "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z"


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def build(tmp_path, handler_by_source, retirements=(), clock=None, sources=(SNPP, N20)):
    def h(request):
        for name, fn in handler_by_source.items():
            if name in request.url.path:
                return fn(request)
        return httpx.Response(404, text="unexpected")
    s = replace(mk_settings(tmp_path, sources=sources, max_retries=0), source_retirements=tuple(retirements))
    return s, TestClient(create_app(s, make_client_factory(h), clock=clock))


good = lambda minutes=20, sat="N20": (lambda r: httpx.Response(200, text=csv_ago(minutes, sat=sat)))
header_only = lambda r: httpx.Response(200, text=HDR)
empty = lambda r: httpx.Response(200, text="")


# 1 -------------------------------------------------------------------------------------------------------------------
def test_1_all_active_products_succeed(tmp_path):
    s, c = build(tmp_path, {SNPP: good(sat="NPP"), N20: good()})
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "ok" and r["active_sources"] == [SNPP, N20] and r["retired_sources"] == []
    assert h["data_status"]["source_basis"] == "active_ok" and h["data_status"]["state"] == "fresh"


# 2 -------------------------------------------------------------------------------------------------------------------
def test_2_one_active_product_fails_while_another_succeeds(tmp_path):
    s, c = build(tmp_path, {SNPP: empty, N20: good()})
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "partial"
    assert h["data_status"]["source_basis"] == "active_partial" and h["data_status"]["state"] == "degraded"
    assert src(h, SNPP)["state"] == "ingest_failed" and src(h, N20)["state"] == "fresh"


# 3 -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["empty body", "plain-text message", "HTTP 500", "timeout"])
def test_3_retired_product_fails_while_all_active_products_succeed(tmp_path, name):
    s, c = build(tmp_path, {SNPP: BAD[name], N20: good()}, [(SNPP, PAST)])
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "ok" and r["active_sources"] == [N20] and r["retired_sources"] == [SNPP]
    assert any(e.startswith(f"{SNPP} (retired):") for e in r["errors"])                       # visible, tagged
    assert src(h, SNPP)["last_attempt_status"] == "failed" and src(h, SNPP)["last_error"]      # visible in its own row
    assert h["data_status"]["source_basis"] == "active_ok" and h["data_status"]["state"] == "fresh"


# 4 -------------------------------------------------------------------------------------------------------------------
def test_4_retired_product_still_returns_valid_observations(tmp_path):
    s, c = build(tmp_path, {SNPP: good(15, "NPP"), N20: good()}, [(SNPP, PAST)])
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "ok" and r["rows_inserted"] == 6                                      # 3 from each product: nothing was thrown away
    assert src(h, SNPP)["lifecycle"] == "retired" and src(h, SNPP)["state"] == "fresh" and src(h, SNPP)["last_rows"]["inserted"] == 3


# 5 -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("label,handler,rows", [
    ("valid fresh rows", good(10), 6),
    ("header only (zero rows)", header_only, 0),
    ("ancient rows", good(60 * 24 * 10), 6),
])
def test_5_all_configured_products_are_retired_is_never_a_clean_success(tmp_path, label, handler, rows):
    s, c = build(tmp_path, {SNPP: handler, N20: handler}, [(SNPP, PAST), (N20, PAST)])
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "partial" and r["active_sources"] == [] and set(r["retired_sources"]) == {SNPP, N20}   # NEVER "ok"
    assert any("no active product" in e for e in r["errors"])
    assert r["rows_inserted"] == rows                                                          # whatever retired products delivered is still stored
    d = h["data_status"]
    assert d["source_basis"] == "all_retired" and d["state"] == "degraded" and d["state"] != "fresh"
    assert h["firms"]["last_attempt_status"] == "partial" and "no active product" in h["firms"]["last_attempt_error"]


# 6 -------------------------------------------------------------------------------------------------------------------
def test_6_no_active_products_and_the_retired_ones_also_fail(tmp_path):
    s, c = build(tmp_path, {SNPP: BAD["HTTP 500"], N20: empty}, [(SNPP, PAST), (N20, PAST)])
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "failed" and r["rows_inserted"] == 0
    assert h["data_status"]["state"] == "ingest_failed" and h["data_status"]["source_basis"] == "all_retired"
    assert all(x["last_attempt_status"] == "failed" and x["last_error"] for x in h["sources"])  # every retired failure stays visible


# 7 -------------------------------------------------------------------------------------------------------------------
def test_7_a_future_retirement_still_counts_as_active(tmp_path):
    s, c = build(tmp_path, {SNPP: empty, N20: good()}, [(SNPP, FUTURE)])
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "partial" and r["active_sources"] == [SNPP, N20] and r["retired_sources"] == []
    assert src(h, SNPP)["lifecycle"] == "retiring" and src(h, SNPP)["retire_at_utc"] == FUTURE
    assert h["data_status"]["source_basis"] == "active_partial"


# 8 -------------------------------------------------------------------------------------------------------------------
def test_8_no_retirement_configuration_means_every_product_is_active(tmp_path):
    s, c = build(tmp_path, {SNPP: empty, N20: empty})
    assert s.source_retirements == ()
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "failed" and r["retired_sources"] == []
    assert [x["lifecycle"] for x in h["sources"]] == ["active", "active"] and h["data_status"]["source_basis"] == "active_failed"


# 9 -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("delta,lifecycle,status", [
    (timedelta(seconds=-1), "retiring", "partial"),    # one second before: still active, its failure counts
    (timedelta(0), "retired", "ok"),                    # EXACTLY at the declared instant: retired
    (timedelta(seconds=1), "retired", "ok"),
])
def test_9_clock_exactly_at_the_retirement_boundary(tmp_path, delta, lifecycle, status):
    clock = Clock(AT + delta)
    s, c = build(tmp_path, {SNPP: empty, N20: good()}, [(SNPP, AT_S)], clock=clock)
    assert c.post("/api/ingest").json()["status"] == status
    h = c.get("/api/health").json()
    assert src(h, SNPP)["lifecycle"] == lifecycle and h["server_time_utc"] == (AT + delta).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_9b_basis_flips_to_all_retired_when_the_clock_crosses_the_boundary(tmp_path):
    clock = Clock(AT - timedelta(minutes=5))
    s, c = build(tmp_path, {SNPP: good(5, "NPP")}, [(SNPP, AT_S)], clock=clock, sources=(SNPP,))
    c.post("/api/ingest")
    assert c.get("/api/health").json()["data_status"]["source_basis"] == "active_ok"
    clock.now = AT                                                                               # no real time passes; only the injected clock moves
    h = c.get("/api/health").json()
    assert h["data_status"]["source_basis"] == "all_retired" and h["sources"][0]["lifecycle"] == "retired"
    clock.now = AT - timedelta(seconds=1)                                                        # and back: the label is computed, not stored
    assert c.get("/api/health").json()["data_status"]["source_basis"] == "active_ok"


def test_9c_before_any_fetch_the_basis_is_not_attempted(tmp_path):
    s, c = build(tmp_path, {SNPP: good(), N20: good()})
    assert c.get("/api/health").json()["data_status"]["source_basis"] == "not_attempted"


# 10 ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [
    ((SNPP, AT_S), (SNPP, "2031-01-01T00:00:00Z")),          # duplicate product
    ((SNPP, "2030-02-30T00:00:00Z"),),                        # impossible calendar date
    ((SNPP, "2030-13-01T00:00:00Z"),),                        # impossible month
    ((SNPP, "2030-01-01T24:00:00Z"),),                        # hour 24
    ((SNPP, "2030-01-01T23:59:60Z"),),                        # leap second
    ((SNPP, "2030-01-01T13:00:00z"),),                        # lowercase z
    ((SNPP, "2030-01-01 13:00:00Z"),),                        # space instead of T
    ((SNPP, "2030-01-01T13:00:00"),),                         # no zone
    ((SNPP, "2030-01-01T13:00:00+00:00"),),                   # offset instead of Z
    ((SNPP, "2030-1-1T3:0:0Z"),),                             # not zero padded
    ((SNPP, ""),),                                            # empty
    (("", AT_S),),                                            # empty product
    (("VIIRS_NOPE_NRT", AT_S),),                              # unknown product
])
def test_10_malformed_duplicate_or_impossible_retirements_are_rejected_at_validation(bad):
    with pytest.raises(ConfigError):
        replace(Settings(), source_retirements=bad).validate()


def test_10b_the_application_refuses_to_start_with_a_bad_retirement(tmp_path):
    with pytest.raises(ConfigError):
        create_app(replace(mk_settings(tmp_path), source_retirements=((SNPP, "tomorrow"),)))


def test_empty_source_list_is_a_startup_error_not_a_silent_state(tmp_path):
    """`no active sources configured` cannot exist at runtime: an empty FIRMS_SOURCES is refused when the app starts."""
    with pytest.raises(ConfigError):
        replace(Settings(), sources=()).validate()


def test_history_is_never_deleted_when_everything_is_retired(tmp_path):
    flag = {"on": True}
    h1 = lambda r: httpx.Response(200, text=csv_ago(30, sat="NPP")) if flag["on"] else httpx.Response(200, text="")
    s, c = build(tmp_path, {SNPP: h1, N20: good()}, [(SNPP, PAST), (N20, PAST)])
    c.post("/api/ingest")
    before = c.get("/api/health").json()["database"]["observation_count"]
    flag["on"] = False
    c.post("/api/ingest")
    assert c.get("/api/health").json()["database"]["observation_count"] == before >= 6
