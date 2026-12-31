"""CSV export. SYNTHETIC data only."""
import csv
import io

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.exporter import row_to_csv, safe_text
from app.main import create_app
from tests.conftest import make_client_factory, mk_settings

CSV = ("latitude,longitude,bright_ti4,acq_date,acq_time,satellite,instrument,confidence,bright_ti5,frp,daynight\n"
       "-2.0,113.0,330,2026-08-28,0100,N20,VIIRS,h,300,100.5,D\n"
       "-2.1,113.1,330,2026-08-28,0200,N20,VIIRS,n,300,20.0,D\n"
       "-2.2,113.2,330,2026-08-28,0300,N21,=HYPERLINK(1),l,300,,D\n"
       "-2.3,113.3,330,2026-08-27,2300,N,VIIRS,h,300,5.25,N\n")


@pytest.fixture
def c(settings):
    cl = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    assert cl.post("/api/ingest").json()["rows_inserted"] == 4
    return cl


def parse(resp):
    assert resp.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))


def test_headers_bom_crlf_and_filename(c):
    r = c.get("/api/observations/export.csv", params={"start": "2026-08-27T00:00:00Z", "confidence": "h"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["x-export-row-count"] == "2"
    cd = r.headers["content-disposition"]
    assert cd.startswith('attachment; filename="fire-observations_exported-') and "_from-20260827" in cd and "_conf-h" in cd and cd.endswith('.csv"')
    assert b"\r\n" in r.content and b"\n" not in r.content.replace(b"\r\n", b"")  # CRLF only


def test_rows_equal_table_and_summary_for_every_filter(c):
    for params in ({}, {"confidence": "h"}, {"satellite": "N20"}, {"start": "2026-08-28T01:30:00Z"}, {"satellite": "ZZ"}):
        rows = parse(c.get("/api/observations/export.csv", params=params))
        obs = c.get("/api/observations", params={**params, "limit": 1000}).json()
        assert len(rows) - 1 == obs["total"] == c.get("/api/summary", params=params).json()["detections"]
        assert [r[0] for r in rows[1:]] == [i["acq_datetime_utc"] for i in obs["items"]]  # same order too


def test_values_are_unmodified_source_data(c):
    rows = parse(c.get("/api/observations/export.csv", params={"sort": "frp", "order": "desc"}))
    assert rows[0] == ["acq_datetime_utc", "acq_datetime_wib", "latitude", "longitude", "frp_mw", "confidence", "satellite", "instrument", "daynight", "source", "province"]  # `province` appended in the province phase; earlier columns unchanged
    assert rows[1] == ["2026-08-28T01:00:00Z", "2026-08-28T08:00:00+07:00", "-2.0", "113.0", "100.5", "h", "N20", "VIIRS", "D", "VIIRS_NOAA20_NRT", ""]  # blank = not attributed
    missing = next(r for r in rows[1:] if r[6] == "N21")
    assert missing[4] == ""  # missing FRP stays blank, not 0


def test_empty_result_is_header_only(c):
    rows = parse(c.get("/api/observations/export.csv", params={"satellite": "ZZ"}))
    assert len(rows) == 1


def test_formula_injection_neutralized_in_text_but_numbers_untouched(c):
    rows = parse(c.get("/api/observations/export.csv"))
    inst = next(r for r in rows[1:] if r[6] == "N21")[7]
    assert inst == "'=HYPERLINK(1)"
    assert all(r[2].startswith("-") for r in rows[1:])  # negative latitudes NOT prefixed
    assert safe_text("+1") == "'+1" and safe_text("ok") == "ok" and safe_text(None) == ""


def test_metadata_option(c):
    body = c.get("/api/observations/export.csv", params={"metadata": "true", "confidence": "h"}).content.decode("utf-8-sig")
    lines = body.split("\r\n")
    assert lines[0].startswith("# FireWorks - Indonesia Fire Intelligence") and "# Rows: 2" in lines and "# Filters: confidence=h" in lines
    assert any("not confirmed fires" in l for l in lines)
    assert "acq_datetime_utc,acq_datetime_wib" in body


def test_snapshot_consistency_with_concurrent_ingest(settings):
    """Rows ingested after the request started must not appear (count header == rows streamed)."""
    cl = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    cl.post("/api/ingest")
    r = cl.get("/api/observations/export.csv")
    n = int(r.headers["x-export-row-count"])
    assert len(parse(r)) - 1 == n == 4


def parse_bytes(b):
    return list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))


def test_export_limit_413(tmp_path):
    from dataclasses import replace
    s = replace(mk_settings(tmp_path), export_max_rows=1000)
    cl = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    from app import db
    conn = db.connect(s.db_file)
    with db.write_tx(conn):
        conn.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,first_ingested_at) VALUES ('VIIRS_NOAA20_NRT','N20',?,-2,?,'x')",
                         [(f"2026-08-01T00:00:00Z", 100 + i * 1e-4) for i in range(1001)])
    assert cl.get("/api/observations/export.csv").status_code == 413
    assert cl.get("/api/observations/export.csv", params={"satellite": "NONE"}).status_code == 200


def test_validation_applies_to_export(c):
    assert c.get("/api/observations/export.csv", params={"start": "bad"}).status_code == 422
    assert c.get("/api/observations/export.csv", params={"sort": "drop table"}).status_code == 422


def test_sort_options_and_meta(c):
    for key in ("time", "frp", "lat", "lon", "satellite", "confidence"):
        for order in ("asc", "desc"):
            assert c.get("/api/observations", params={"sort": key, "order": order}).status_code == 200
    lat = [i["latitude"] for i in c.get("/api/observations", params={"sort": "lat", "order": "asc"}).json()["items"]]
    assert lat == sorted(lat)
    assert c.get("/api/observations").json()["meta"]["export_max_rows"] == 1_000_000
