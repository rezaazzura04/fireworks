import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import TEST_KEY, make_client_factory


def test_health_empty_db_is_honest(api):
    h = api.get("/api/health").json()
    assert h["observations"]["freshness"] == "no_data"
    assert h["firms"]["last_successful_ingest_at"] is None
    assert h["database"]["observation_count"] == 0
    assert TEST_KEY not in str(h)  # key is never exposed


def test_ingest_dedup_and_counts(api):
    r1 = api.post("/api/ingest").json()
    assert (r1["status"], r1["rows_fetched"], r1["rows_inserted"], r1["rows_duplicate"], r1["rows_rejected"]) == ("partial", 4, 3, 1, 2)   # the shared sample has 2 rejected rows of 6 (33%): above the default MAX_REJECT_RATIO (10%), so NOT a clean 'ok'
    r2 = api.post("/api/ingest").json()  # re-ingest identical data -> nothing new
    assert r2["rows_inserted"] == 0 and r2["rows_duplicate"] == 4
    assert api.get("/api/observations").json()["total"] == 3


def test_observations_filters_sort_and_wib(api):
    api.post("/api/ingest")
    d = api.get("/api/observations", params={"confidence": "h"}).json()
    assert d["total"] == 1
    item = d["items"][0]
    assert item["acq_datetime_utc"] == "2026-08-28T01:12:00Z"
    assert item["acq_datetime_wib"] == "2026-08-28T08:12:00+07:00"
    by_frp = api.get("/api/observations", params={"sort": "frp", "order": "asc"}).json()["items"]
    assert [i["frp_mw"] for i in by_frp] == [15.7, 28.3, 42.6]
    assert api.get("/api/observations", params={"start": "2026-08-28T00:00:00Z"}).json()["total"] == 2
    assert api.get("/api/observations", params={"confidence": "x"}).status_code == 422


def test_health_after_ingest_reports_separate_timestamps(api):
    api.post("/api/ingest")
    h = api.get("/api/health").json()
    assert h["observations"]["latest_acquisition_utc"] == "2026-08-28T01:12:00Z"
    assert h["observations"]["freshness"] == "stale"  # synthetic data is old; ingest success != fresh data
    assert h["firms"]["last_successful_ingest_at"] is not None


def test_failed_ingest_preserves_data_and_reports_error(settings, csv_text):
    state = {"ok": True}

    def handler(req):
        return httpx.Response(200, text=csv_text) if state["ok"] else httpx.Response(500)

    c = TestClient(create_app(settings, make_client_factory(handler)))
    c.post("/api/ingest")
    state["ok"] = False
    r = c.post("/api/ingest").json()
    assert r["status"] == "failed" and r["errors"]
    assert c.get("/api/observations").json()["total"] == 3  # last good data preserved
    assert c.get("/api/health").json()["firms"]["last_attempt_status"] == "failed"


def test_ingest_without_key_returns_503(tmp_path):
    from tests.conftest import mk_settings
    c = TestClient(create_app(mk_settings(tmp_path, map_key="")))
    assert c.post("/api/ingest").status_code == 503
    assert c.get("/api/health").json()["firms"]["key_configured"] is False


def test_summary_includes_indonesia_kpi_field(api):
    summary = api.get("/api/summary").json()
    assert "detections_in_indonesia" in summary
