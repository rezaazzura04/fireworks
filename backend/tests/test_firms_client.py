import httpx
import pytest

from app.firms_client import FirmsAuthError, FirmsClient, FirmsFormatError, FirmsTransientError, parse_csv
from tests.conftest import TEST_KEY


def client(handler, retries=2, sleeps=None):
    return FirmsClient(TEST_KEY, "https://example.test/api/area/csv", max_retries=retries,
                       transport=httpx.MockTransport(handler),
                       sleep=(sleeps.append if sleeps is not None else (lambda _: None)))


def test_parse_normalizes_and_rejects(csv_text):
    r = parse_csv(csv_text, "VIIRS_NOAA20_NRT")
    assert len(r.rows) == 4 and r.rejected == 2  # 1 bad lat, 1 negative FRP
    first = r.rows[0]
    assert first.acq_datetime_utc == "2026-08-28T01:12:00Z"  # "112" zero-padded to 0112
    assert r.rows[1].acq_datetime_utc == "2026-08-28T00:07:00Z"  # "7" -> 0007
    assert first.confidence == "h" and first.frp_mw == 42.6


def test_parse_rejects_plain_text_error():
    with pytest.raises(FirmsFormatError):
        parse_csv("Invalid MAP_KEY.", "X")


def test_parse_missing_columns():
    with pytest.raises(FirmsFormatError):
        parse_csv("latitude,longitude\n1,2\n", "X")


def test_retry_with_exponential_backoff_then_success(csv_text):
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, text=csv_text)

    assert client(handler, retries=3, sleeps=sleeps).fetch_csv("VIIRS_NOAA20_NRT", "1,2,3,4", 1) == csv_text
    assert len(calls) == 3 and sleeps == [1, 2]


def test_retries_exhausted_raises_transient():
    with pytest.raises(FirmsTransientError):
        client(lambda r: httpx.Response(500), retries=1).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)


def test_no_retry_on_auth_error():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(403)

    with pytest.raises(FirmsAuthError):
        client(handler).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)
    assert len(calls) == 1


def test_invalid_key_body_detected():
    with pytest.raises(FirmsAuthError):
        client(lambda r: httpx.Response(200, text="Invalid MAP_KEY.")).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)


def test_key_never_leaks_in_transport_errors():
    def handler(req):
        raise httpx.ConnectError(f"cannot reach {req.url}")

    with pytest.raises(FirmsTransientError) as ei:
        client(handler, retries=0).fetch_csv("VIIRS_NOAA20_NRT", "a", 1)
    assert TEST_KEY not in str(ei.value)
