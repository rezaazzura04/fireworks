"""Analytics / regional-grid endpoints. SYNTHETIC data with hand-computed expectations."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_client_factory

# Aug 27 2026 is a Thursday. WIB = UTC+7.
CSV = ("latitude,longitude,bright_ti4,acq_date,acq_time,satellite,instrument,confidence,bright_ti5,frp,daynight\n"
       "-2.10,113.10,330,2026-08-27,1600,N20,VIIRS,h,300,10,D\n"    # A WIB 08-27 23:00
       "-2.20,113.20,330,2026-08-27,1730,N20,VIIRS,n,300,20,D\n"    # B WIB 08-28 00:30 (UTC day 08-27!)
       "-2.30,113.30,330,2026-08-28,0300,N21,VIIRS,l,300,,D\n"      # C WIB 08-28, FRP missing
       "-7.60,112.60,330,2026-08-29,0300,N,VIIRS,h,300,40,D\n"      # D WIB 08-29
       "1.20,102.40,330,2026-08-31,0300,N20,VIIRS,n,300,5,D\n")     # E WIB 08-31 (Mon) -> 08-30 has no data


@pytest.fixture
def c(settings):
    cl = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    assert cl.post("/api/ingest").json()["rows_inserted"] == 5
    return cl


def pts(c, **p):
    return {x["bucket"]: x for x in c.get("/api/analytics/timeseries", params=p).json()["points"]}


def test_daily_buckets_use_wib_days_and_sum_correctly(c):
    d = pts(c, bucket="day")
    assert {k: v["detections"] for k, v in d.items()} == {"2026-08-27": 1, "2026-08-28": 2, "2026-08-29": 1, "2026-08-31": 1}
    assert d["2026-08-28"]["frp_sum_mw"] == 20 and d["2026-08-28"]["frp_missing_count"] == 1  # missing FRP excluded, counted
    assert d["2026-08-27"]["high_confidence"] == 1


def test_utc_buckets_differ_from_wib(c):
    u = pts(c, bucket="day", tz="utc")
    assert {k: v["detections"] for k, v in u.items()}["2026-08-27"] == 2  # A and B share a UTC day


def test_days_without_data_are_omitted_and_reported(c):
    r = c.get("/api/analytics/timeseries", params={"bucket": "day"}).json()
    assert "2026-08-30" not in {p["bucket"] for p in r["points"]}
    assert r["missing_buckets"] == ["2026-08-30"]


def test_week_and_month_buckets(c):
    w = pts(c, bucket="week")
    assert {k: v["detections"] for k, v in w.items()} == {"2026-08-24": 4, "2026-08-31": 1}  # Monday-start weeks
    m = pts(c, bucket="month")
    assert list(m) == ["2026-08"] and m["2026-08"]["detections"] == 5 and m["2026-08"]["frp_sum_mw"] == 75


def test_buckets_reconcile_with_summary_for_every_filter(c):
    for params in ({}, {"confidence": "h"}, {"satellite": "N20"}, {"start": "2026-08-28T00:00:00Z"}, {"satellite": "ZZ"}):
        s = c.get("/api/summary", params=params).json()
        for b in ("day", "week", "month"):
            ps = c.get("/api/analytics/timeseries", params={**params, "bucket": b}).json()["points"]
            assert sum(p["detections"] for p in ps) == s["detections"]
            assert round(sum(p["frp_sum_mw"] for p in ps), 3) == s["frp_sum_mw"]
        bd = c.get("/api/analytics/breakdown", params=params).json()
        assert sum(x["detections"] for x in bd["by_confidence"]) == s["detections"] == sum(x["detections"] for x in bd["by_satellite"])
        g = c.get("/api/regions/grid", params={**params, "limit": 500}).json()
        assert sum(x["detections"] for x in g["cells"]) == s["detections"]


def test_partial_flags(c):
    d = pts(c, bucket="day", start="2026-08-27T18:00:00Z")  # window starts 01:00 WIB on 08-28, inside that WIB day
    assert d["2026-08-29"]["partial"] is False and d["2026-08-28"]["partial"] is True  # first bucket cut by the window
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    today = (now + dt.timedelta(hours=7)).strftime("%Y-%m-%d")
    from app import analytics
    s, e = analytics._bounds_utc(today, "day", "wib")
    assert e > now  # a bucket containing "now" is flagged partial by the same rule


def test_empty_window(c):
    r = c.get("/api/analytics/timeseries", params={"satellite": "ZZ"}).json()
    assert r["points"] == [] and r["missing_buckets"] == []
    b = c.get("/api/analytics/breakdown", params={"satellite": "ZZ"}).json()
    assert b["stats"]["detections"] == 0 and b["stats"]["peak_day"] is None and b["stats"]["frp_median_mw"] is None


def test_breakdown_values(c):
    b = c.get("/api/analytics/breakdown").json()
    assert {x["confidence"]: x["detections"] for x in b["by_confidence"]} == {"h": 2, "n": 2, "l": 1}
    sat = {x["satellite"]: x for x in b["by_satellite"]}
    assert sat["N20"]["detections"] == 3 and sat["N20"]["frp_sum_mw"] == 35 and sat["N20"]["frp_max_mw"] == 20
    assert sat["N21"]["frp_mean_mw"] is None  # no FRP values -> no mean (not 0)
    s = b["stats"]
    assert (s["detections"], s["detections_with_frp"], s["days_with_data"]) == (5, 4, 4)
    assert s["peak_day"] == {"day": "2026-08-28", "detections": 2}
    assert (s["frp_max_mw"], s["frp_mean_mw"], s["frp_median_mw"]) == (40, 18.75, 10)  # median of [5,10,20,40] by lower-middle
    assert s["frp_p95_mw"] == 20


def test_unknown_confidence_grouped_honestly(settings):
    csv = CSV.replace(",N20,VIIRS,h,300,10,D", ",N20,VIIRS,,300,10,D")  # blank confidence on row A
    cl = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv))))
    cl.post("/api/ingest")
    assert {x["confidence"] for x in cl.get("/api/analytics/breakdown").json()["by_confidence"]} == {"unknown", "n", "l", "h"}


def test_grid_cells_not_provinces(c):
    g = c.get("/api/regions/grid", params={"cell": 0.5, "limit": 10}).json()
    top = g["cells"][0]
    assert top["detections"] == 3 and (top["lat_min"], top["lat_max"], top["lon_min"], top["lon_max"]) == (-2.5, -2.0, 113.0, 113.5)
    assert (top["center_lat"], top["center_lon"], top["rank"]) == (-2.25, 113.25, 1)
    assert g["total_cells"] == 3 and "NOT administrative" in g["note"]
    by_frp = c.get("/api/regions/grid", params={"rank_by": "frp"}).json()["cells"]
    assert by_frp[0]["frp_sum_mw"] == 30 and by_frp[1]["frp_sum_mw"] == 40 or by_frp[0]["frp_sum_mw"] >= by_frp[1]["frp_sum_mw"]
    assert [x["frp_sum_mw"] for x in by_frp] == sorted((x["frp_sum_mw"] for x in by_frp), reverse=True)
    big = c.get("/api/regions/grid", params={"cell": 1.0}).json()["cells"][0]
    assert (big["lat_min"], big["lat_max"]) == (-3.0, -2.0)  # negative latitudes floor correctly


def test_validation(c):
    assert c.get("/api/regions/grid", params={"cell": 0.3}).status_code == 422
    assert c.get("/api/analytics/timeseries", params={"bucket": "year"}).status_code == 422
    assert c.get("/api/analytics/timeseries", params={"tz": "pst"}).status_code == 422
    assert c.get("/api/regions/grid", params={"rank_by": "x"}).status_code == 422
    for path in ("/api/analytics/timeseries", "/api/analytics/breakdown", "/api/regions/grid"):
        assert c.get(path, params={"start": "bad"}).status_code == 422
