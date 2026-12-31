"""Ingestion quality gate (v3.1): a product whose answer has MORE than MAX_REJECT_RATIO rejected rows is recorded as 'partial', not 'ok'.
SYNTHETIC bodies, fake FIRMS transport, no network. These pin what THIS application does; they say nothing about the rejection rate real NASA data would show.

Definition: ratio = rejected / (accepted + rejected). Comparison is STRICT (a ratio exactly equal to the threshold is still 'ok'). No rows at all -> ratio 0.
A response in which EVERY row is rejected is a failure whatever the threshold (unchanged v3 rule). A valid empty response is 'ok'. A malformed one is 'failed'."""
import logging
import math
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.ingest import exceeds_reject_threshold, rejection_ratio
from app.main import create_app
from tests.conftest import TEST_KEY, make_client_factory, mk_settings
from tests.test_firms_data_quality import HDR, N20, ago, row
from tests.test_source_status import csv_ago

SNPP = "VIIRS_SNPP_NRT"
PAST = "2020-01-01T00:00:00Z"


def body(good, bad):
    """`good` valid rows (distinct coordinates, so none is a duplicate) + `bad` rows with an unusable confidence value."""
    return (HDR + "".join(row(ago(30 + i), lon=100.0 + i * 0.01) for i in range(good))
            + "".join(row(ago(30 + good + i), lon=120.0 + i * 0.01, conf="zzz") for i in range(bad)))


def build(tmp_path, handler, sources=(N20,), **kw):
    s = replace(mk_settings(tmp_path, sources=sources, max_retries=0), **kw)
    return s, TestClient(create_app(s, make_client_factory(handler)))


def serve(text):
    return lambda r: httpx.Response(200, text=text)


# ---------------- the pure rule ----------------
def test_ratio_is_rejected_over_all_rows_and_zero_rows_is_zero_not_an_error():
    assert rejection_ratio(9, 1) == 0.1 and rejection_ratio(1, 9) == 0.9
    assert rejection_ratio(0, 0) == 0.0                        # a valid empty answer: no division by zero


@pytest.mark.parametrize("accepted,rejected,threshold,expected", [
    (0, 0, 0.10, False),          # nothing returned: nothing to reject
    (20, 0, 0.10, False),         # all valid
    (19, 1, 0.10, False),         # 5%: a small number of rejected rows
    (18, 2, 0.10, False),         # exactly 10%: boundary is NOT exceeded (strict comparison)
    (17, 3, 0.10, True),          # 15%
    (90, 10, 0.10, False), (89, 11, 0.10, True),
    (7, 3, 0.3, False),           # 3 of 10 against 0.3: exact arithmetic, not tipped over by binary floating point
    (6, 4, 0.3, True),
    (1, 9, 0.10, True),           # 90% rejected
    (99, 1, 0.0, True),           # threshold 0: any rejected row degrades
    (100, 0, 0.0, False),
    (1, 99, 1.0, False),          # threshold 1: never degrades on ratio alone
    (0, 5, 1.0, False),           # (all-rejected is handled earlier, as a failure, by run_ingest)
])
def test_threshold_boundaries(accepted, rejected, threshold, expected):
    assert exceeds_reject_threshold(accepted, rejected, threshold) is expected


# ---------------- configuration ----------------
def test_default_threshold_is_ten_percent():
    assert Settings().max_reject_ratio == 0.10


def test_threshold_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("MAX_REJECT_RATIO", "0.25")
    assert load_settings().max_reject_ratio == 0.25


@pytest.mark.parametrize("raw", ["-0.01", "1.01", "2", "nan", "inf", "ten", ""])
def test_an_invalid_threshold_is_refused_at_startup(monkeypatch, raw):
    monkeypatch.setenv("MAX_REJECT_RATIO", raw)
    with pytest.raises(ConfigError):
        load_settings()


@pytest.mark.parametrize("v", [0, 0.0, 1, 1.0, 0.1])
def test_boundary_values_of_the_threshold_are_accepted(v):
    assert Settings(max_reject_ratio=v).validate().max_reject_ratio == v


@pytest.mark.parametrize("v", [-0.0001, 1.0001, math.nan, math.inf])
def test_out_of_range_values_are_refused_by_validate_and_by_create_app(tmp_path, v):
    with pytest.raises(ConfigError):
        Settings(max_reject_ratio=v).validate()
    with pytest.raises(ConfigError):
        create_app(mk_settings(tmp_path, max_reject_ratio=v))


# ---------------- through the whole ingest (single product) ----------------
def test_all_rows_valid_is_ok(tmp_path):
    s, c = build(tmp_path, serve(body(20, 0)))
    r = c.post("/api/ingest").json()
    assert (r["status"], r["rows_inserted"], r["rows_rejected"], r["degraded_sources"]) == ("ok", 20, 0, [])
    h = c.get("/api/health").json()
    assert h["sources"][0]["last_attempt_status"] == "ok" and h["data_status"]["source_basis"] == "active_ok"


def test_a_few_rejected_rows_under_the_threshold_stay_ok_but_visible(tmp_path):
    s, c = build(tmp_path, serve(body(19, 1)))            # 5% < 10%
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "ok" and r["rows_inserted"] == 19 and r["rows_rejected"] == 1 and r["degraded_sources"] == []
    assert any("1 rows rejected" in e for e in r["errors"])                      # still not silent
    assert h["sources"][0]["last_rows"] == {"fetched": 19, "inserted": 19, "rejected": 1}


def test_regression_ninety_percent_rejected_is_no_longer_reported_ok(tmp_path):
    """The defect found in the v3 audit: 1 valid row + 9 rejected rows was recorded as a clean 'ok' run and a green dashboard."""
    s, c = build(tmp_path, serve(body(1, 9)))
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    src = h["sources"][0]
    assert r["status"] == "partial" and r["status"] != "ok"
    assert (r["rows_fetched"], r["rows_inserted"], r["rows_rejected"]) == (1, 1, 9)        # the valid row is kept; diagnostic counts preserved
    assert r["degraded_sources"] == [N20] and r["max_reject_ratio"] == 0.10
    assert any("9 of 10 rows rejected (90.0%)" in e and "not fully trustworthy" in e for e in r["errors"])
    assert src["last_attempt_status"] == "partial" and "9 of 10" in src["last_error"]
    assert src["last_success_at"] is not None                                              # it answered: not 'never ingested'
    assert src["state"] == "degraded" and h["data_status"]["state"] == "degraded"           # the dashboard no longer says fresh/green
    assert h["data_status"]["source_basis"] == "active_partial"
    assert h["firms"]["last_attempt_status"] == "partial"


def test_the_exact_threshold_is_ok_one_row_more_is_partial(tmp_path):
    s, c = build(tmp_path, serve(body(18, 2)))            # exactly 10%
    assert c.post("/api/ingest").json()["status"] == "ok"
    s, c = build(tmp_path / "b", serve(body(17, 3)))      # 15%
    assert c.post("/api/ingest").json()["status"] == "partial"


def test_the_threshold_is_configurable_in_both_directions(tmp_path):
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir(); (tmp_path / "c").mkdir()
    s, c = build(tmp_path / "a", serve(body(1, 9)), max_reject_ratio=1.0)     # opted out of the ratio check
    assert c.post("/api/ingest").json()["status"] == "ok"
    s, c = build(tmp_path / "b", serve(body(99, 1)), max_reject_ratio=0.0)    # strictest: any rejected row degrades
    assert c.post("/api/ingest").json()["status"] == "partial"
    s, c = build(tmp_path / "c", serve(body(6, 4)), max_reject_ratio=0.5)     # 40% < 50%
    assert c.post("/api/ingest").json()["status"] == "ok"


@pytest.mark.parametrize("threshold", [0.10, 1.0])
def test_every_row_rejected_is_a_failure_whatever_the_threshold(tmp_path, threshold):
    s, c = build(tmp_path, serve(body(0, 5)), max_reject_ratio=threshold)
    r = c.post("/api/ingest").json()
    assert r["status"] == "failed" and r["rows_inserted"] == 0 and r["degraded_sources"] == []
    assert c.get("/api/health").json()["sources"][0]["last_attempt_status"] == "failed"


def test_a_valid_empty_response_is_ok_not_partial_and_not_a_parser_failure(tmp_path):
    s, c = build(tmp_path, serve(HDR))
    r = c.post("/api/ingest").json()
    assert (r["status"], r["rows_fetched"], r["rows_rejected"], r["degraded_sources"]) == ("ok", 0, 0, [])
    assert c.get("/api/health").json()["sources"][0]["last_attempt_status"] == "ok"


@pytest.mark.parametrize("text", ["", "Invalid MAP_KEY.", "<html>502</html>", "lat,lon\n1,2\n"])
def test_a_malformed_response_is_still_a_failure(tmp_path, text):
    s, c = build(tmp_path, serve(text))
    r = c.post("/api/ingest").json()
    assert r["status"] == "failed" and r["degraded_sources"] == []


def test_repeating_a_degraded_response_stays_partial_and_adds_no_duplicates(tmp_path):
    s, c = build(tmp_path, serve(body(1, 9)))
    assert c.post("/api/ingest").json()["status"] == "partial"
    r2 = c.post("/api/ingest").json()
    assert r2["status"] == "partial" and r2["rows_inserted"] == 0
    assert c.get("/api/health").json()["database"]["observation_count"] == 1


def test_recovery_the_next_clean_response_makes_the_product_ok_again(tmp_path):
    state = {"text": body(1, 9)}
    s, c = build(tmp_path, lambda r: httpx.Response(200, text=state["text"]))
    assert c.post("/api/ingest").json()["status"] == "partial"
    state["text"] = body(10, 0)
    assert c.post("/api/ingest").json()["status"] == "ok"
    assert c.get("/api/health").json()["sources"][0]["last_attempt_status"] == "ok"


# ---------------- aggregation across products ----------------
def two_products(tmp_path, by_source, **kw):
    def handler(request):
        for name, text in by_source.items():
            if name in request.url.path:
                return httpx.Response(200, text=text) if text is not None else httpx.Response(500)
        return httpx.Response(404)
    return build(tmp_path, handler, sources=(SNPP, N20), **kw)


def statuses(c):
    return {s["source"]: s["last_attempt_status"] for s in c.get("/api/health").json()["sources"]}


def test_one_degraded_product_makes_the_run_partial_while_the_clean_one_stays_ok(tmp_path):
    s, c = two_products(tmp_path, {SNPP: body(1, 9), N20: body(10, 0)})
    r = c.post("/api/ingest").json()
    assert r["status"] == "partial" and r["degraded_sources"] == [SNPP]
    assert statuses(c) == {SNPP: "partial", N20: "ok"}
    assert c.get("/api/health").json()["data_status"]["source_basis"] == "active_partial"


def test_all_products_clean_is_ok(tmp_path):
    s, c = two_products(tmp_path, {SNPP: body(10, 0), N20: body(10, 0)})
    assert c.post("/api/ingest").json()["status"] == "ok"


def test_every_active_product_degraded_is_partial_not_failed(tmp_path):
    s, c = two_products(tmp_path, {SNPP: body(1, 9), N20: body(1, 9)})
    r = c.post("/api/ingest").json()
    assert r["status"] == "partial" and sorted(r["degraded_sources"]) == sorted([SNPP, N20])
    assert c.get("/api/health").json()["data_status"]["source_basis"] == "active_partial"     # they answered: not 'active_failed'


def test_a_failed_product_next_to_a_degraded_one_is_partial(tmp_path):
    s, c = two_products(tmp_path, {SNPP: None, N20: body(1, 9)})
    r = c.post("/api/ingest").json()
    assert r["status"] == "partial" and statuses(c) == {SNPP: "failed", N20: "partial"}


def test_a_failure_in_one_product_still_leaves_the_clean_one_ok_and_the_run_partial(tmp_path):     # established v3 behaviour, unchanged
    s, c = two_products(tmp_path, {SNPP: None, N20: body(10, 0)})
    assert c.post("/api/ingest").json()["status"] == "partial" and statuses(c) == {SNPP: "failed", N20: "ok"}


def test_every_product_failing_is_failed(tmp_path):
    s, c = two_products(tmp_path, {SNPP: None, N20: ""})
    assert c.post("/api/ingest").json()["status"] == "failed"


def test_a_degraded_RETIRED_product_does_not_degrade_the_run_but_its_own_row_says_so(tmp_path):
    s, c = two_products(tmp_path, {SNPP: body(1, 9), N20: body(10, 0)}, source_retirements=((SNPP, PAST),))
    r = c.post("/api/ingest").json()
    assert r["status"] == "ok" and r["retired_sources"] == [SNPP]
    assert statuses(c) == {SNPP: "partial", N20: "ok"}
    assert any(e.startswith(f"{SNPP} (retired):") and "9 of 10" in e for e in r["errors"])


# ---------------- diagnostics without leaking ----------------
def test_the_quality_message_has_counts_but_no_secret_and_no_raw_rows(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    s, c = build(tmp_path, serve(body(1, 9)))
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    quality = next(e for e in r["errors"] if "above MAX_REJECT_RATIO" in e)
    assert "zzz" not in quality and "100.0" not in quality and "120.0" not in quality          # no raw field values in the new message
    assert TEST_KEY not in str(r) and TEST_KEY not in str(h) and TEST_KEY not in caplog.text
