"""The GeoJSON served to the map must be VALID and consistent with the source file, while the source file, its hash and
its provenance stay untouched. Synthetic fixture (always runs) + the real 38-province file (skipped when not fetched)."""
import hashlib
import json
from pathlib import Path

import pytest

from tests.local_data import real_boundary_tests_enabled
from fastapi.testclient import TestClient
from shapely.geometry import Point, shape

from app.boundaries import Boundaries
from app.main import create_app
from tests.boundary_builders import build, curved_bowtie, write
from tests.conftest import mk_settings

SYN = Path(__file__).parent / "fixtures" / "SYNTHETIC_provinces.geojson"
REAL = Path(__file__).resolve().parent.parent / "data" / "boundaries" / "indonesia-38-provinces.geojson"
REAL_SHA = "97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027"
needs_real = pytest.mark.skipif(not real_boundary_tests_enabled(REAL), reason="opt-in local-data test: needs the fetched 38-province file AND FIREWORKS_TEST_REAL_BOUNDARIES=1 (see tests/local_data.py)")
EPS = 1e-9


def coords(geom):
    t = geom["type"]
    polys = [geom["coordinates"]] if t == "Polygon" else geom["coordinates"]
    return [tuple(pt) for poly in polys for ring in poly for pt in ring]


def check_public(public: bytes, source: bytes, expect_repaired: set):
    """Every consistency rule between the served document and the source document."""
    src, pub = json.loads(source), json.loads(public)
    assert pub["type"] == "FeatureCollection" and len(pub["features"]) == len(src["features"])      # same number of features
    for sf, pf in zip(src["features"], pub["features"]):
        assert pf["properties"] == sf["properties"]                                                  # same names/properties, same order
        assert pf.get("id") == sf.get("id")
        g = shape(pf["geometry"])
        assert g.geom_type in ("Polygon", "MultiPolygon") and g.is_valid and not g.is_empty            # the point of the fix
        name = sf["properties"]["PROVINSI"]      # explicit key: the real file lists other properties first
        if name in expect_repaired:
            assert shape(sf["geometry"]).is_valid is False                                           # it really needed repair
            assert all(g.distance(Point(x, y)) <= EPS for x, y in coords(sf["geometry"]))            # every original vertex survives
            b0, b1 = shape(sf["geometry"]).bounds, g.bounds
            assert b1[0] >= b0[0] - EPS and b1[1] >= b0[1] - EPS and b1[2] <= b0[2] + EPS and b1[3] <= b0[3] + EPS  # nothing outside
        else:
            assert pf["geometry"] == sf["geometry"]                                                  # untouched features are byte-for-byte the same geometry
    return pub


@pytest.fixture
def client(tmp_path):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN))
    return TestClient(create_app(s))


def test_public_geojson_is_valid_consistent_and_declares_the_change(client):
    src_bytes = SYN.read_bytes()
    r = client.get("/api/boundaries/provinces")
    pub = check_public(r.content, src_bytes, {"Provinsi Uji C (bowtie)"})
    assert pub["ifi_provenance"] == {"source_sha256": hashlib.sha256(src_bytes).hexdigest(),
                                     "repaired_features": ["Provinsi Uji C (bowtie)"], "note": pub["ifi_provenance"]["note"]}
    assert "Source file unchanged" in pub["ifi_provenance"]["note"]
    assert r.headers["x-boundary-source-sha256"] == hashlib.sha256(src_bytes).hexdigest()


def test_source_file_hash_and_bytes_are_untouched_by_loading_and_serving(client):
    before = SYN.read_bytes()
    client.get("/api/boundaries/provinces"); client.get("/api/health")
    assert SYN.read_bytes() == before
    b = Boundaries.from_file(SYN)
    assert b.raw == before and b.sha256 == hashlib.sha256(before).hexdigest() and b.geojson_bytes != b.raw
    assert b.repaired_names == ("Provinsi Uji C (bowtie)",) and b.version.endswith(b.sha256[:8])   # provenance fields come from the SOURCE bytes


def test_served_geometry_is_exactly_the_geometry_used_for_attribution(tmp_path):
    b = Boundaries.from_file(SYN)
    feats = [(f["properties"]["PROVINSI"], shape(f["geometry"])) for f in json.loads(b.geojson_bytes)["features"]]
    mismatches = []
    for i in range(-12, 13):            # lat -3 .. 3
        for j in range(0, 65):          # lon 98 .. 114
            lat, lon = i * 0.25, 98 + j * 0.25
            hit = next((n for n, g in feats if g.intersects(Point(lon, lat))), None)
            if b.attribute(lat, lon) != hit:
                mismatches.append((lat, lon))
    assert mismatches == []
    assert b.attribute(1.0, 110.3) == "Provinsi Uji C (bowtie)" and b.attribute(1.0, 111.7) == "Provinsi Uji C (bowtie)"   # both repaired lobes
    assert b.attribute(1.8, 111.0) is None                                                                            # the gap between the lobes stays empty


def test_valid_source_is_served_unchanged_without_a_change_notice(tmp_path):
    fc = json.loads(SYN.read_text())
    fc["features"] = fc["features"][:2]                     # A and B are valid; no repair needed
    p = tmp_path / "valid.geojson"
    p.write_text(json.dumps(fc))
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(p))
    r = TestClient(create_app(s)).get("/api/boundaries/provinces")
    assert r.content == p.read_bytes() and "ifi_provenance" not in r.json()      # nothing changed, so nothing to declare
    assert r.headers["x-boundary-repaired-features"] == "0"


def test_unavailable_boundaries_still_return_404(tmp_path):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(tmp_path / "nope.geojson"))
    assert TestClient(create_app(s)).get("/api/boundaries/provinces").status_code == 404


@needs_real
def test_real_file_public_document_has_38_valid_features_and_untouched_source(tmp_path):
    src = REAL.read_bytes()
    assert hashlib.sha256(src).hexdigest() == REAL_SHA                       # the source file is the pinned one, unchanged
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(REAL))
    r = TestClient(create_app(s)).get("/api/boundaries/provinces")
    pub = check_public(r.content, src, {"Papua Barat", "Maluku"})
    assert len(pub["features"]) == 38 and len({f["properties"]["PROVINSI"] for f in pub["features"]}) == 38
    assert sorted(pub["ifi_provenance"]["repaired_features"]) == ["Maluku", "Papua Barat"] and pub["ifi_provenance"]["source_sha256"] == REAL_SHA
    assert r.headers["x-boundary-repaired-features"] == "2" and REAL.read_bytes() == src


@needs_real
def test_real_file_served_geometry_matches_attribution_on_control_points():
    from app.control_points import CONTROL_POINTS
    b = Boundaries.from_file(REAL)
    feats = [(f["properties"]["PROVINSI"], shape(f["geometry"])) for f in json.loads(b.geojson_bytes)["features"]]
    for name, la, lo, exp, coastal in CONTROL_POINTS:
        served = next((n for n, g in feats if g.intersects(Point(lo, la))), None)
        assert served == b.attribute(la, lo), name


def test_38_feature_synthetic_file_with_a_detailed_invalid_feature_keeps_every_feature_and_vertex(tmp_path):
    """Always runs (no real file needed): catches a public document that drops a feature or simplifies a repaired geometry."""
    fc = build()
    target = fc["features"][7]["properties"]["PROVINSI"]
    ring = curved_bowtie()
    fc["features"][7]["geometry"] = {"type": "Polygon", "coordinates": [ring]}
    assert shape(fc["features"][7]["geometry"]).is_valid is False and len(ring) > 90
    path = write(tmp_path, fc)
    src = Path(path).read_bytes()
    b = Boundaries.from_file(path)
    pub = check_public(b.geojson_bytes, src, {target})
    assert len(pub["features"]) == 38 and [f["properties"]["PROVINSI"] for f in pub["features"]] == [f["properties"]["PROVINSI"] for f in fc["features"]]
    assert sum(len(r) for poly in (shape(pub["features"][7]["geometry"]).geoms if shape(pub["features"][7]["geometry"]).geom_type == "MultiPolygon" else [shape(pub["features"][7]["geometry"])]) for r in [poly.exterior.coords]) >= len(ring) - 2
    assert b.repaired == 1 and pub["ifi_provenance"]["repaired_features"] == [target]
