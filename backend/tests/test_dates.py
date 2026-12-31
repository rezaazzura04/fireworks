import pytest

from app.main import parse_ts_param


@pytest.fixture
def loaded(api):
    assert api.post("/api/ingest").json()["rows_inserted"] == 3  # obs at 08-27T23:59Z, 08-28T00:07Z, 08-28T01:12Z
    return api


def total(c, **p):
    r = c.get("/api/observations", params=p)
    assert r.status_code == 200, r.text
    return r.json()["total"]


@pytest.mark.parametrize("bad", ["yesterday", "2026-13-01", "2026-08-28T25:00:00Z", "", "12345", "2026-08-28T00:00:00.5Z", "0000-01-01", "3000-01-01"])
def test_invalid_timestamps_422(loaded, bad):
    for name in ("start", "end"):
        assert loaded.get("/api/observations", params={name: bad}).status_code == 422


def test_start_must_precede_end(loaded):
    a, b = "2026-08-28T00:00:00Z", "2026-08-28T06:00:00Z"
    assert loaded.get("/api/observations", params={"start": b, "end": a}).status_code == 422
    assert loaded.get("/api/observations", params={"start": a, "end": a}).status_code == 422
    assert total(loaded, start=a, end=b) == 2


def test_timezone_offsets_normalized_to_utc(loaded):
    assert parse_ts_param("2026-08-28T07:07:00+07:00", "x") == "2026-08-28T00:07:00Z"
    assert parse_ts_param("2026-08-27T17:07:00-07:00", "x") == "2026-08-28T00:07:00Z"
    assert parse_ts_param("2026-08-28T00:07:00z", "x") == "2026-08-28T00:07:00Z"
    assert parse_ts_param("2026-08-28T00:07:00", "x") == "2026-08-28T00:07:00Z"  # naive = UTC
    assert parse_ts_param("2026-08-28", "x") == "2026-08-28T00:00:00Z"
    assert parse_ts_param("2026-08-28T07:07:00 07:00", "x") == "2026-08-28T00:07:00Z"  # unencoded '+'
    # 07:07 WIB == 00:07 UTC: filtering by offset must equal filtering by UTC
    assert total(loaded, start="2026-08-28T07:07:00+07:00") == total(loaded, start="2026-08-28T00:07:00Z") == 2


def test_boundaries_start_inclusive_end_exclusive(loaded):
    assert total(loaded, start="2026-08-28T00:07:00Z") == 2  # the 00:07 observation is included
    assert total(loaded, start="2026-08-28T00:08:00Z") == 1
    assert total(loaded, end="2026-08-28T00:07:00Z") == 1    # the 00:07 observation is excluded
    assert total(loaded, end="2026-08-28T00:08:00Z") == 2
    assert total(loaded, start="2026-08-28T00:07:00Z", end="2026-08-28T00:08:00Z") == 1


def test_wib_conversion_preserved(loaded):
    it = loaded.get("/api/observations", params={"sort": "time", "order": "asc"}).json()["items"]
    assert it[0]["acq_datetime_utc"] == "2026-08-27T23:59:00Z"
    assert it[0]["acq_datetime_wib"] == "2026-08-28T06:59:00+07:00"


def test_bad_satellite_param_422(loaded):
    assert loaded.get("/api/observations", params={"satellite": "N20;DROP"}).status_code == 422
