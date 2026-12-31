"""Summary / points / facets endpoints share one filter definition. SYNTHETIC data."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_client_factory

CSV = ("latitude,longitude,bright_ti4,acq_date,acq_time,satellite,instrument,confidence,bright_ti5,frp,daynight\n"
       "-2.0,113.0,330,2026-08-28,0100,N20,VIIRS,h,300,100.5,D\n"
       "-2.1,113.1,330,2026-08-28,0200,N20,VIIRS,n,300,20.0,D\n"
       "-2.2,113.2,330,2026-08-28,0300,N21,VIIRS,l,300,,D\n"      # FRP missing
       "-2.3,113.3,330,2026-08-27,2300,N,VIIRS,h,300,5.25,N\n")


@pytest.fixture
def c(settings):
    cl = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    assert cl.post("/api/ingest").json()["rows_inserted"] == 4
    return cl


def test_summary_values_and_missing_frp_not_invented(c):
    s = c.get("/api/summary").json()
    assert (s["detections"], s["high_confidence"], s["frp_missing_count"]) == (4, 2, 1)
    assert s["frp_sum_mw"] == 125.75  # 100.5 + 20 + 5.25; missing FRP is NOT counted as 0-with-claim
    assert s["provinces_attributed"] is None and "boundaries" in s["provinces_unavailable_reason"]
    assert s["newest_acquisition_utc"] == "2026-08-28T03:00:00Z"


def test_summary_empty_window_is_zero_not_error(c):
    s = c.get("/api/summary", params={"start": "2030-01-01T00:00:00Z"}).json()
    assert (s["detections"], s["high_confidence"], s["frp_sum_mw"], s["newest_acquisition_utc"]) == (0, 0, 0, None)


@pytest.mark.parametrize("params", [
    {}, {"confidence": "h"}, {"satellite": "N20"}, {"start": "2026-08-28T01:30:00Z"},
    {"start": "2026-08-27T00:00:00Z", "end": "2026-08-28T02:00:00Z", "confidence": "h"}, {"satellite": "ZZ"},
])
def test_kpis_points_and_observations_agree_for_every_filter(c, params):
    s = c.get("/api/summary", params=params).json()
    o = c.get("/api/observations", params={**params, "limit": 1000}).json()
    p = c.get("/api/points", params=params).json()
    assert s["detections"] == o["total"] == p["meta"]["total"] == len(p["features"]) == len(o["items"])
    assert round(sum(f["properties"]["frp"] or 0 for f in p["features"]), 3) == s["frp_sum_mw"]


def test_points_geojson_shape_and_coordinates(c):
    p = c.get("/api/points", params={"confidence": "h"}).json()
    assert p["type"] == "FeatureCollection" and p["meta"]["truncated"] is False
    top = p["features"][0]
    assert top["geometry"] == {"type": "Point", "coordinates": [113.0, -2.0]}  # [lon, lat]
    assert top["properties"]["frp"] == 100.5 and top["properties"]["time_utc"] == "2026-08-28T01:00:00Z"


def test_points_truncation_is_flagged_and_keeps_highest_frp(c):
    p = c.get("/api/points", params={"limit": 2}).json()
    assert p["meta"]["truncated"] is True and p["meta"]["total"] == 4 and len(p["features"]) == 2
    assert [f["properties"]["frp"] for f in p["features"]] == [100.5, 20.0]


def test_filters_validated_on_all_endpoints(c):
    for path in ("/api/summary", "/api/points", "/api/observations"):
        assert c.get(path, params={"start": "nope"}).status_code == 422
        assert c.get(path, params={"start": "2026-08-29T00:00:00Z", "end": "2026-08-28T00:00:00Z"}).status_code == 422
        assert c.get(path, params={"confidence": "z"}).status_code == 422


def test_facets(c):
    assert c.get("/api/facets").json()["satellites"] == ["N", "N20", "N21"]
