"""Province attribution end to end with the SYNTHETIC boundary fixture (A = lon 100-102, B = lon 102-104, lat -2..0)."""
import csv
import io
import sqlite3
import threading
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.boundaries import Boundaries
from app.main import create_app
from app.filters import Filters
from app.scheduler import IngestScheduler
from tests.conftest import make_client_factory, mk_settings

SYN = Path(__file__).parent / "fixtures" / "SYNTHETIC_provinces.geojson"
CSV = ("latitude,longitude,bright_ti4,acq_date,acq_time,satellite,instrument,confidence,bright_ti5,frp,daynight\n"
       "-1.0,101.0,330,2026-08-28,0100,N20,VIIRS,h,300,10,D\n"     # A
       "-0.5,100.5,330,2026-08-28,0200,N20,VIIRS,n,300,20,D\n"     # A
       "-1.0,103.0,330,2026-08-28,0300,N21,VIIRS,n,300,5,D\n"      # B
       "5.0,101.0,330,2026-08-28,0400,N20,VIIRS,l,300,7,D\n"       # outside every polygon
       "-1.0,99.98,330,2026-08-28,0500,N,VIIRS,h,300,,D\n")        # ~2.2 km west of A: strict None / snap5 -> A


def app_for(tmp_path, csv=CSV, **kw):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN), **kw)
    return s, TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv))))


@pytest.fixture
def c(tmp_path):
    s, cl = app_for(tmp_path)
    assert cl.post("/api/ingest").json()["rows_inserted"] == 5
    cl.settings = s
    return cl


def test_ingest_attributes_rows_and_records_version(c):
    items = {i["acq_datetime_utc"][11:16]: i["province"] for i in c.get("/api/observations", params={"limit": 10}).json()["items"]}
    assert items == {"01:00": "Provinsi Uji A", "02:00": "Provinsi Uji A", "03:00": "Provinsi Uji B", "04:00": None, "05:00": None}
    conn = db.connect(c.settings.db_file)
    vers = {r[0] for r in conn.execute("SELECT DISTINCT province_ver FROM observations")}
    assert vers == {c.get("/api/health").json()["provinces"]["version"]}      # unmatched rows carry the version too ("tried, outside")


def test_summary_counts_and_coverage_are_exact(c):
    s = c.get("/api/summary").json()
    assert s["provinces_attributed"] == 2 and s["provinces_unavailable_reason"] is None
    assert s["province_coverage"] == {"attributed": 3, "unmatched": 2, "pending": 0}
    assert c.get("/api/summary", params={"province": "Provinsi Uji B"}).json()["provinces_attributed"] == 1
    z = c.get("/api/summary", params={"satellite": "ZZ"}).json()
    assert z["provinces_attributed"] is None and "no detections" in z["provinces_unavailable_reason"]  # never a made-up 0


def test_indonesia_scope_reconciles_every_endpoint(c):
    raw = c.get("/api/summary").json()
    expected = raw["province_coverage"]["attributed"]
    params = {"scope": "indonesia"}
    scoped = c.get("/api/summary", params=params).json()
    assert scoped["detections"] == expected == 3
    assert scoped["filters"]["scope"] == "indonesia"
    assert c.get("/api/summary", params={"scope": "all"}).json()["detections"] == raw["detections"] == 5
    assert c.get("/api/summary", params={"scope": "xyz"}).status_code == 422
    assert c.get("/api/points", params=params).json()["meta"]["total"] == expected
    assert c.get("/api/observations", params=params).json()["total"] == expected
    exported = c.get("/api/observations/export.csv", params=params).content.decode("utf-8-sig")
    assert len(list(csv.reader(io.StringIO(exported)))) - 1 == expected
    assert sum(p["detections"] for p in c.get("/api/analytics/timeseries", params=params).json()["points"]) == expected
    assert c.get("/api/analytics/breakdown", params=params).json()["stats"]["detections"] == expected
    assert sum(p["detections"] for p in c.get("/api/regions/grid", params=params).json()["cells"]) == expected
    assert c.get("/api/regions/provinces", params=params).json()["coverage"]["total"] == expected


def test_scope_sql_preserves_default_and_combines_parameterized_filters():
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE TABLE observations (province TEXT, confidence TEXT)")
        conn.executemany("INSERT INTO observations VALUES (?,?)", [("A", "h"), (None, "h"), ("B", "n")])
        for scope, expected in ((None, 2), ("all", 2), ("indonesia", 1)):
            f = Filters(confidence="h", scope=scope)
            clause, args = f.sql()
            assert args == ["h"]
            assert conn.execute(f"SELECT COUNT(*) FROM observations {clause}", args).fetchone()[0] == expected
            assert f.echo()["scope"] == scope
    finally:
        conn.close()


def test_province_filter_reconciles_on_every_endpoint(c):
    for params in ({"province": "Provinsi Uji A"}, {"province": "Provinsi Uji A", "confidence": "h"}, {"province": "Provinsi Uji B", "satellite": "N21"}, {"province": "Nope"}):
        s = c.get("/api/summary", params=params).json()
        o = c.get("/api/observations", params={**params, "limit": 100}).json()
        p = c.get("/api/points", params=params).json()
        e = list(csv.reader(io.StringIO(c.get("/api/observations/export.csv", params=params).content.decode("utf-8-sig"))))
        assert s["detections"] == o["total"] == p["meta"]["total"] == len(e) - 1
        assert all(i["province"] == params["province"] for i in o["items"])
        for b in ("day", "week", "month"):
            assert sum(x["detections"] for x in c.get("/api/analytics/timeseries", params={**params, "bucket": b}).json()["points"]) == s["detections"]
        assert sum(x["detections"] for x in c.get("/api/analytics/breakdown", params=params).json()["by_satellite"]) == s["detections"]
        assert sum(x["detections"] for x in c.get("/api/regions/grid", params={**params, "limit": 100}).json()["cells"]) == s["detections"]


def test_province_filter_validation(c):
    for bad in ("A;DROP", "x" * 61, "<script>"):
        assert c.get("/api/summary", params={"province": bad}).status_code == 422


def test_ranking_sums_to_attributed_and_reports_unmatched(c):
    r = c.get("/api/regions/provinces").json()
    assert [(x["province"], x["detections"]) for x in r["provinces"]] == [("Provinsi Uji A", 2), ("Provinsi Uji B", 1)]
    assert r["coverage"]["attributed"] == sum(x["detections"] for x in r["provinces"]) == 3 and r["coverage"]["unmatched"] == 2
    assert r["provinces"][0]["share_of_detections"] == 0.4 and r["provinces"][0]["frp_sum_mw"] == 30
    by_frp = c.get("/api/regions/provinces", params={"rank_by": "frp"}).json()["provinces"]
    assert [x["province"] for x in by_frp] == ["Provinsi Uji A", "Provinsi Uji B"]
    assert "outside every polygon" in r["note"] and r["boundary_status"] == "ok"
    assert c.get("/api/regions/provinces", params={"rank_by": "x"}).status_code == 422


def test_facets_health_points_and_export_carry_province(c):
    assert c.get("/api/facets").json()["provinces"] == ["Provinsi Uji A", "Provinsi Uji B"]
    h = c.get("/api/health").json()["provinces"]
    assert (h["status"], h["features"], h["repaired_geometries"], h["rows_pending"], h["snap_km"]) == ("ok", 3, 1, False, 0.0)
    pts = c.get("/api/points").json()["features"]
    assert {f["properties"]["province"] for f in pts} == {"Provinsi Uji A", "Provinsi Uji B", None}
    rows = list(csv.reader(io.StringIO(c.get("/api/observations/export.csv", params={"province": "Provinsi Uji A"}).content.decode("utf-8-sig"))))
    assert rows[0][-1] == "province" and {r[-1] for r in rows[1:]} == {"Provinsi Uji A"}


def test_boundary_geojson_endpoint_serves_valid_geometry_and_keeps_source_unmodified(c):
    # Replaces the old assertion `r.content == <source bytes>`, which required the endpoint to serve the INVALID source geometry.
    import hashlib, json
    from shapely.geometry import shape
    before = SYN.read_bytes()
    r = c.get("/api/boundaries/provinces")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    assert r.headers["x-boundary-version"].startswith("SYNTHETIC_provinces-")
    assert r.headers["x-boundary-source-sha256"] == hashlib.sha256(before).hexdigest() and r.headers["x-boundary-repaired-features"] == "1"
    assert all(shape(f["geometry"]).is_valid for f in r.json()["features"])   # what the frontend receives is valid
    assert r.content != before                                                # ...which is not the (invalid) source document
    assert SYN.read_bytes() == before                                         # the source file itself is never touched


def test_startup_backfills_existing_rows_and_version_change_reattributes(tmp_path):
    # 1) rows ingested while attribution is disabled -> province_ver NULL
    off = TestClient(create_app(mk_settings(tmp_path), make_client_factory(lambda r: httpx.Response(200, text=CSV))))
    off.post("/api/ingest")
    assert off.get("/api/summary").json()["provinces_attributed"] is None
    # 2) restart with boundaries on -> automatic backfill, nothing pending
    s, on = app_for(tmp_path)
    assert on.get("/api/summary").json()["provinces_attributed"] == 2 and on.get("/api/health").json()["provinces"]["rows_pending"] is False
    assert on.get("/api/summary").json()["province_coverage"] == {"attributed": 3, "unmatched": 2, "pending": 0}
    # 3) changing PROVINCE_SNAP_KM changes the version -> all rows re-attributed (the 2.2 km row becomes A)
    s2, snap = app_for(tmp_path, province_snap_km=5.0)
    assert snap.get("/api/summary").json()["province_coverage"] == {"attributed": 4, "unmatched": 1, "pending": 0}
    assert snap.get("/api/health").json()["provinces"]["version"].endswith("|snap5km")
    # 4) and back to strict again
    s3, strict = app_for(tmp_path)
    assert strict.get("/api/summary").json()["province_coverage"]["attributed"] == 3


def test_migration_002_is_additive_on_an_existing_database(tmp_path):
    from app.db import MIGRATIONS_DIR
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN))
    conn = sqlite3.connect(s.db_file)  # a database exactly as the earlier phases left it: only migration 001
    conn.executescript((MIGRATIONS_DIR / "001_init.sql").read_text())
    conn.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
    conn.execute("INSERT INTO schema_migrations VALUES ('001_init.sql')")
    conn.execute("""INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at)
                    VALUES ('VIIRS_NOAA20_NRT','N20','2026-08-28T01:00:00Z',-1.0,101.0,12.5,'h','2026-08-28T02:00:00Z')""")
    conn.commit(); conn.close()
    cl = TestClient(create_app(s))
    it = cl.get("/api/observations").json()["items"][0]
    assert (it["frp_mw"], it["confidence"], it["acq_datetime_utc"], it["province"]) == (12.5, "h", "2026-08-28T01:00:00Z", "Provinsi Uji A")
    cols = {r[1] for r in sqlite3.connect(s.db_file).execute("PRAGMA table_info(observations)")}
    assert {"province", "province_ver"} <= cols and "frp_mw" in cols


def test_scheduler_attributes_with_boundaries(tmp_path):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN))
    create_app(s)
    b = Boundaries.from_file(SYN)
    sch = IngestScheduler(s, make_client_factory(lambda r: httpx.Response(200, text=CSV)), boundaries=b, interval_seconds=600)
    assert sch.tick() == "ok"
    rows = db.connect(s.db_file).execute("SELECT province FROM observations ORDER BY acq_datetime_utc").fetchall()
    assert [r[0] for r in rows] == ["Provinsi Uji A", "Provinsi Uji A", "Provinsi Uji B", None, None]


def test_duplicates_keep_their_first_attribution_and_do_not_double_count(c):
    r2 = c.post("/api/ingest").json()
    assert r2["rows_inserted"] == 0 and c.get("/api/summary").json()["province_coverage"]["attributed"] == 3
