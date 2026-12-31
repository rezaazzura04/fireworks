"""NASA FIRMS client + parser + ingest data quality. SYNTHETIC bodies, fake HTTP transports, no network.
These pin what THIS application does for each kind of answer. They say nothing about what NASA really returns
(in particular not what it returns for a retired product): that needs a live check."""
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.firms_client import (FirmsAuthError, FirmsClient, FirmsError, FirmsFormatError, FirmsRateLimitError, FirmsTransientError,
                              MAX_RETRY_AFTER_SECONDS, parse_csv)
from app.main import create_app
from tests.conftest import make_client_factory, mk_settings
from tests.test_source_status import HDR, csv_ago

N20 = "VIIRS_NOAA20_NRT"
KEY = "TESTKEY_SYNTHETIC_0000"


def row(t, lat=-2.0, lon=113.0, sat="N20", conf="n", frp="5"):
    return f"{lat},{lon},330,{t:%Y-%m-%d},{t:%H%M},{sat},VIIRS,{conf},300,{frp},D\n"


def ago(minutes):
    return datetime.now(timezone.utc) - timedelta(minutes=minutes)


# ---------------- a valid answer with zero observations is not a malformed answer ----------------
def test_header_only_is_valid_zero_observations_even_with_bom_and_crlf():
    for body in (HDR, "\ufeff" + HDR, HDR.replace("\n", "\r\n")):
        r = parse_csv(body, N20)
        assert r.rows == [] and r.rejected == 0


@pytest.mark.parametrize("body", [
    "", " \n\t\r\n", "Invalid MAP_KEY.", "Too many requests", "<html><body>502 Bad Gateway</body></html>", '{"error": "unavailable"}',
    "lat,lon,frp\n1,2,3\n",                                                                   # a CSV, but not the FIRMS one
    "latitude is out of range for this request\n",                                           # a sentence that merely STARTS with the word
    "Latitude: invalid, longitude: invalid\n",
    "latitude,longitude,acq_date,acq_time,satellite,confidence\n1,2,2026-01-01,0100,N,n\n",   # 'frp' column disappeared
    "latitude,longitude,acq_date,acq_time,satellite,confidence,frp,frp\n1,2,2026-01-01,0100,N,n,5,6\n",   # duplicated column name
])
def test_malformed_bodies_are_errors_never_silently_zero_observations(body):
    with pytest.raises(FirmsFormatError):
        parse_csv(body, N20)


def test_reordered_columns_and_unknown_extra_columns_are_accepted():
    t = ago(30)
    body = f"frp,extra_note,latitude,longitude,acq_date,acq_time,satellite,confidence,daynight\n7,hello,-2.0,113.0,{t:%Y-%m-%d},{t:%H%M},N20,h,N\n"
    r = parse_csv(body, N20)
    assert len(r.rows) == 1 and r.rows[0].frp_mw == 7.0 and r.rows[0].confidence == "h" and r.rows[0].daynight == "N"


def test_a_row_with_the_wrong_number_of_fields_is_rejected_not_repaired():
    t = ago(30)
    r = parse_csv(HDR + row(t) + f"-2.0,113.0,330,{t:%Y-%m-%d},{t:%H%M},N20,VIIRS,n,300,5,D,EXTRA,FIELDS\n", N20)
    assert len(r.rows) == 1 and r.rejected == 1


# ---------------- through the whole ingest ----------------
def app_for(tmp_path, handler, **kw):
    s = replace(mk_settings(tmp_path, sources=(N20,), max_retries=0), **kw)
    return s, TestClient(create_app(s, make_client_factory(handler)))


def test_every_row_rejected_counts_the_product_as_failed_and_stores_nothing(tmp_path):
    bad = HDR + row(ago(30), conf="zzz") + row(ago(31), lat=999)
    s, c = app_for(tmp_path, lambda r: httpx.Response(200, text=bad))
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert r["status"] == "failed" and r["rows_inserted"] == 0 and r["rows_rejected"] == 2
    assert any("every row rejected" in e for e in r["errors"])
    assert h["sources"][0]["last_attempt_status"] == "failed" and h["database"]["observation_count"] == 0


def test_partial_rejection_keeps_the_good_rows_and_keeps_the_rejection_visible(tmp_path):
    body = HDR + row(ago(30)) + row(ago(31), lon=113.5) + row(ago(32), conf="zzz")
    s, c = app_for(tmp_path, lambda r: httpx.Response(200, text=body))
    r = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    # 1 of 3 rows rejected (33%) is above the default MAX_REJECT_RATIO (10%): the good rows are kept, but the run is 'partial', not a clean 'ok'
    assert r["status"] == "partial" and r["rows_inserted"] == 2 and r["rows_rejected"] == 1
    assert any("1 rows rejected" in e for e in r["errors"])                                  # not silent
    assert h["sources"][0]["last_rows"] == {"fetched": 2, "inserted": 2, "rejected": 1}


def test_fetching_the_same_observations_repeatedly_is_idempotent(tmp_path):
    body = HDR + row(ago(30)) + row(ago(31), lon=113.5)
    s, c = app_for(tmp_path, lambda r: httpx.Response(200, text=body))
    first = c.post("/api/ingest").json()
    counts = [c.get("/api/health").json()["database"]["observation_count"]]
    for _ in range(3):
        again = c.post("/api/ingest").json()
        assert again["rows_fetched"] == 2 and again["rows_inserted"] == 0 and again["rows_duplicate"] == 2
        counts.append(c.get("/api/health").json()["database"]["observation_count"])
    assert first["rows_inserted"] == 2 and counts == [2, 2, 2, 2]


def test_same_detection_from_another_sensor_is_stored_for_each_source(tmp_path):
    t = ago(30)
    body20 = HDR + row(t, sat="N20")
    body21 = HDR + row(t, sat="N21")
    s = replace(mk_settings(tmp_path, sources=("VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")), max_retries=0)

    def handler(request):
        return httpx.Response(200, text=body20 if "NOAA20" in str(request.url) else body21)

    c = TestClient(create_app(s, make_client_factory(handler)))
    result = c.post("/api/ingest").json()
    assert result["rows_fetched"] == 2 and result["rows_inserted"] == 2 and result["rows_duplicate"] == 0
    assert c.get("/api/summary").json()["detections"] == 2


def test_late_arriving_older_observations_are_stored_and_the_newest_stays_the_newest(tmp_path):
    t_new, t_mid, t_old = ago(30), ago(90), ago(300)
    bodies = iter([HDR + row(t_mid), HDR + row(t_mid) + row(t_old, lon=114.0) + row(t_new, lon=115.0)])
    s, c = app_for(tmp_path, lambda r: httpx.Response(200, text=next(bodies)))
    assert c.post("/api/ingest").json()["rows_inserted"] == 1
    second = c.post("/api/ingest").json()
    h = c.get("/api/health").json()
    assert second["rows_inserted"] == 2 and second["rows_duplicate"] == 1                    # the OLD row arrived late and was still kept
    assert h["database"]["observation_count"] == 3
    assert h["observations"]["latest_acquisition_utc"] == t_new.strftime("%Y-%m-%dT%H:%M:00Z")


def test_source_and_reported_satellite_are_stored_separately_and_never_rewritten(tmp_path):
    """`source` = the product we asked for; `satellite` = what the row says. A mismatch is kept as delivered (it is not enforced, because the live
    satellite codes are not verified yet): run scripts.verify_live and compare."""
    body = HDR + row(ago(30), sat="N")
    s, c = app_for(tmp_path, lambda r: httpx.Response(200, text=body))
    c.post("/api/ingest")
    item = c.get("/api/observations", params={"limit": 10}).json()["items"][0]
    assert item["source"] == N20 and item["satellite"] == "N"


# ---------------- retries are bounded and honour reasonable server delays ----------------
def client_with(handler, retries=3):
    slept: list[float] = []
    return FirmsClient(KEY, "https://firms.example/api/area/csv", 5, retries, transport=httpx.MockTransport(handler), sleep=slept.append), slept


def test_retries_are_bounded_by_max_retries_and_back_off_exponentially():
    calls = []
    c, slept = client_with(lambda r: (calls.append(1), httpx.Response(503))[1], retries=3)
    with pytest.raises(FirmsTransientError):
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert len(calls) == 4 and slept == [1.0, 2.0, 4.0]                                       # 1 try + 3 retries, never more


def test_server_requested_delay_is_honoured_up_to_the_cap_and_never_beyond():
    calls = []
    c, slept = client_with(lambda r: (calls.append(1), httpx.Response(429, headers={"Retry-After": str(MAX_RETRY_AFTER_SECONDS)}))[1], retries=2)
    with pytest.raises(FirmsRateLimitError):
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert slept == [float(MAX_RETRY_AFTER_SECONDS)] * 2 and len(calls) == 3                  # waited as asked, total bounded by retries x cap
    calls.clear()
    c2, slept2 = client_with(lambda r: (calls.append(1), httpx.Response(429, headers={"Retry-After": str(MAX_RETRY_AFTER_SECONDS + 1)}))[1], retries=5)
    with pytest.raises(FirmsRateLimitError, match="not retrying now"):
        c2.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert len(calls) == 1 and slept2 == []                                                   # too long to block a worker: one request, no sleeping


@pytest.mark.parametrize("value", ["soon", "-5", "", "1e9x", "Mon, 32 Foo 2030"])
def test_unusable_retry_after_falls_back_to_the_normal_backoff(value):
    calls = []
    c, slept = client_with(lambda r: (calls.append(1), httpx.Response(429, headers={"Retry-After": value}))[1], retries=2)
    with pytest.raises(FirmsRateLimitError):
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert slept == [1.0, 2.0]


def test_auth_failures_are_not_retried():
    calls = []
    c, slept = client_with(lambda r: (calls.append(1), httpx.Response(403, text="forbidden"))[1], retries=5)
    with pytest.raises(FirmsAuthError):
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert len(calls) == 1 and slept == []


# ---------------- the key never leaves the server ----------------
def test_redirects_are_not_followed_so_the_key_is_never_sent_to_another_host():
    seen = []
    def handler(request):
        seen.append(str(request.url.host))
        return httpx.Response(302, headers={"Location": "https://evil.example/collect"})
    c, _ = client_with(handler)
    with pytest.raises(FirmsError) as e:
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    assert seen == ["firms.example"] and KEY not in str(e.value) and "302" in str(e.value)


@pytest.mark.parametrize("make", [
    lambda r: httpx.Response(400, text=f"bad request for {r.url}"),                          # a server that echoes our URL (and so our key)
    lambda r: httpx.Response(500, text=f"boom {r.url}"),
    lambda r: httpx.Response(200, text=f"Invalid request: {r.url}"),
    lambda r: httpx.Response(200, text=f"Service notice for {r.url.path}"),
    lambda r: (_ for _ in ()).throw(httpx.ConnectError(f"cannot connect to {r.url}")),       # a transport error that embeds the URL
])
def test_the_key_never_appears_in_api_payloads_or_logs_even_if_the_server_echoes_it(tmp_path, caplog, make):
    caplog.set_level(logging.DEBUG)
    s, c = app_for(tmp_path, make)
    assert s.map_key == KEY
    bodies = [c.post("/api/ingest").text, c.get("/api/health").text, c.get("/openapi.json").text]
    assert all(KEY not in b for b in bodies)
    assert KEY not in caplog.text


@pytest.mark.parametrize("make", [
    lambda r: httpx.Response(400, text=f"bad request for {r.url}"),
    lambda r: httpx.Response(404, text=f"nothing at {r.url}"),
    lambda r: (_ for _ in ()).throw(httpx.ConnectError(f"cannot connect to {r.url}")),
    lambda r: (_ for _ in ()).throw(httpx.ReadTimeout(f"timed out calling {r.url}")),
])
def test_the_client_itself_scrubs_the_key_from_every_error_it_raises(make):
    """Independent of the callers (run_ingest and verify_live scrub again): the exception text, its cause and its context carry no key."""
    c, _ = client_with(make, retries=1)
    with pytest.raises(FirmsError) as e:
        c.fetch_csv(N20, "95,-11.5,141.5,6.5", 2)
    err = e.value
    chain = [err, err.__cause__, err.__context__]
    assert all(KEY not in str(x) and KEY not in repr(x) for x in chain if x is not None)
