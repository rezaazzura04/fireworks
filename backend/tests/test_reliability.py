import logging
import httpx
import pytest

from app import ingest as ingest_mod
from app.db import connect
from app.firms_client import FirmsClient, FirmsRateLimitError, FirmsError, parse_retry_after
from tests.conftest import TEST_KEY, mk_settings


def client(handler, retries=3, sleeps=None):
    return FirmsClient(TEST_KEY, "https://example.test/api/area/csv", max_retries=retries,
                       transport=httpx.MockTransport(handler), sleep=(sleeps.append if sleeps is not None else (lambda _: None)))


def test_429_retry_after_honored_then_success(csv_text):
    calls, sleeps = [], []

    def h(req):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "7"}) if len(calls) == 1 else httpx.Response(200, text=csv_text)

    assert client(h, sleeps=sleeps).fetch_csv("VIIRS_NOAA20_NRT", "95,-11,141,6", 1) == csv_text
    assert sleeps == [7.0]  # max(backoff=1, retry-after=7)


def test_503_retry_after_smaller_than_backoff_uses_backoff(csv_text):
    calls, sleeps = [], []

    def h(req):
        calls.append(1)
        return httpx.Response(503, headers={"Retry-After": "0"}) if len(calls) < 3 else httpx.Response(200, text=csv_text)

    client(h, sleeps=sleeps).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)
    assert sleeps == [1, 2]


def test_huge_retry_after_fails_fast_without_sleeping():
    sleeps, calls = [], []

    def h(req):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "3600"})

    with pytest.raises(FirmsRateLimitError):
        client(h, sleeps=sleeps).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)
    assert sleeps == [] and len(calls) == 1


def test_429_exhausted_raises_rate_limit_error():
    with pytest.raises(FirmsRateLimitError):
        client(lambda r: httpx.Response(429), retries=1).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)


def test_parse_retry_after_forms():
    assert parse_retry_after("12") == 12.0 and parse_retry_after(None) is None and parse_retry_after("garbage") is None
    assert parse_retry_after("Wed, 21 Oct 2026 07:28:00 GMT") is not None


def test_request_validation_before_network():
    c = client(lambda r: pytest.fail("no request expected"))
    with pytest.raises(FirmsError):
        c.fetch_csv("MODIS_NRT", "a", 1)
    with pytest.raises(FirmsError):
        c.fetch_csv("VIIRS_NOAA20_NRT", "a", 6)


def test_unexpected_exception_is_scrubbed():
    def h(req):
        raise RuntimeError(f"boom {req.url}")

    with pytest.raises(FirmsError) as ei:
        client(h).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)
    assert TEST_KEY not in str(ei.value)


def test_key_redacted_from_logs_even_if_logged_directly(api, caplog):
    caplog.set_level(logging.DEBUG)
    logging.getLogger("anything").warning("GET https://x/%s/VIIRS", TEST_KEY)
    api.post("/api/ingest")
    assert TEST_KEY not in caplog.text
    assert "***" in caplog.text


def test_httpx_request_logging_does_not_expose_url(api, caplog):
    caplog.set_level(logging.DEBUG)
    api.post("/api/ingest")
    assert TEST_KEY not in caplog.text


def test_all_rows_rejected_counts_source_as_failed(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.conftest import make_client_factory
    bad = "latitude,longitude,acq_date,acq_time,satellite,confidence,frp\n1,2,2026-08-28,0100,N20,80,5\n"  # numeric confidence = wrong format
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=bad))))
    r = c.post("/api/ingest").json()
    assert r["status"] == "failed" and r["rows_inserted"] == 0 and r["rows_rejected"] == 1
    assert any("format change" in e for e in r["errors"])


def test_partial_source_failure_reported(tmp_path, csv_text):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.conftest import make_client_factory
    s = mk_settings(tmp_path, sources=("VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT"))
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_text) if "NOAA20" in str(r.url) else httpx.Response(500))))
    r = c.post("/api/ingest").json()
    assert r["status"] == "partial" and r["rows_inserted"] == 3
    assert any("VIIRS_NOAA21_NRT" in e for e in r["errors"])
    assert TEST_KEY not in str(r)


def test_unexpected_failure_does_not_leave_run_stuck(settings, monkeypatch):
    import app.ingest as m
    from app.config import Settings
    conn = connect(settings.db_file)
    from app.db import init_db
    init_db(settings.db_file)
    monkeypatch.setattr(m, "parse_csv", lambda *a, **k: (_ for _ in ()).throw(ValueError("kaboom " + TEST_KEY)))
    cl = client(lambda r: httpx.Response(200, text="latitude,longitude\n"))
    with pytest.raises(ValueError):
        m.run_ingest(conn, cl, settings)
    row = conn.execute("SELECT status, error FROM ingestion_runs ORDER BY id DESC LIMIT 1").fetchone()
    assert row["status"] == "failed" and TEST_KEY not in row["error"]
    # lock released, next run can start
    monkeypatch.undo()
