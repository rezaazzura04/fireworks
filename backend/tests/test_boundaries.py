"""Boundary loading/validation + attribution logic with a SYNTHETIC 3-polygon fixture (always runs), and
qualification of the real 38-province file (runs only when the user has fetched it; see data/boundaries/README.md)."""
import json
import shutil
from pathlib import Path

import pytest

from tests.local_data import real_boundary_tests_enabled

from app.boundaries import Boundaries, BoundaryError, load_boundaries
from app.control_points import CONTROL_POINTS, OPEN_SEA
from tests.conftest import mk_settings

SYN = Path(__file__).parent / "fixtures" / "SYNTHETIC_provinces.geojson"
REAL = Path(__file__).resolve().parent.parent / "data" / "boundaries" / "indonesia-38-provinces.geojson"
needs_real = pytest.mark.skipif(not real_boundary_tests_enabled(REAL), reason="opt-in local-data test: needs the fetched 38-province file AND FIREWORKS_TEST_REAL_BOUNDARIES=1 (see tests/local_data.py)")


def write(tmp_path, obj, name="b.geojson"):
    p = tmp_path / name
    p.write_text(json.dumps(obj) if not isinstance(obj, str) else obj)
    return p


def fc(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def feat(name, coords, prop="PROVINSI", gtype="Polygon"):
    return {"type": "Feature", "properties": {prop: name}, "geometry": {"type": gtype, "coordinates": coords}}


SQ = [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]


# ---------------- synthetic fixture ----------------
def test_synthetic_load_and_repair_is_in_memory_only():
    before = SYN.read_bytes()
    b = Boundaries.from_file(SYN)
    assert b.names == ["Provinsi Uji A", "Provinsi Uji B", "Provinsi Uji C (bowtie)"] and b.repaired == 1
    assert SYN.read_bytes() == before and b.raw == before  # file never modified; served bytes == file bytes
    assert b.version.startswith("SYNTHETIC_provinces-") and len(b.version.split("-")[-1]) == 8


def test_inside_outside_and_shared_edge_is_deterministic():
    b = Boundaries.from_file(SYN)
    got = b.attribute_many([(-1, 101), (-1, 103), (-1, 102.0), (5, 101), (-1, 99.5)])
    assert got[:2] == ["Provinsi Uji A", "Provinsi Uji B"]
    assert got[2] == "Provinsi Uji A"            # on the shared border -> lowest index, always the same answer
    assert got[3] is None and got[4] is None     # outside every polygon -> not guessed
    assert b.attribute(-1, 101) == "Provinsi Uji A" and b.attribute_many([]) == []


def test_repaired_bowtie_still_attributes():
    b = Boundaries.from_file(SYN)
    assert b.attribute(1.0, 110.5) == "Provinsi Uji C (bowtie)" or b.attribute(0.5, 110.5) is not None


def test_snap_is_opt_in_distance_bounded_and_versioned():
    strict, snap = Boundaries.from_file(SYN), Boundaries.from_file(SYN, snap_km=5)
    near, far = (-1, 99.98), (-1, 99.0)  # ~2.2 km and ~111 km west of A
    assert strict.attribute(*near) is None and snap.attribute(*near) == "Provinsi Uji A"
    assert snap.attribute(*far) is None
    assert strict.version != snap.version and snap.version.endswith("|snap5km")


@pytest.mark.parametrize("obj,msg", [
    ("not json{", "not valid JSON"),
    ({"type": "Feature"}, "FeatureCollection"),
    (fc(), "non-empty"),
    (fc(feat("A", SQ), feat("A", SQ)), "duplicate"),
    (fc({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": SQ}}), "missing/empty"),
    (fc(feat("A", [0, 0], gtype="Point")), "Polygon/MultiPolygon"),
    (fc(feat("A", [[[500000, 9000000], [500100, 9000000], [500100, 9000100], [500000, 9000000]]])), "wrong CRS"),
    (fc(feat("A", [[[0, 100], [1, 100], [1, 101], [0, 100]]])), "wrong CRS"),
    ({**fc(feat("A", SQ)), "crs": {"properties": {"name": "urn:ogc:def:crs:EPSG::3857"}}}, "not WGS84"),
])
def test_invalid_files_rejected(tmp_path, obj, msg):
    with pytest.raises(BoundaryError, match=msg):
        Boundaries.from_file(write(tmp_path, obj))


def test_wrong_name_property_rejected_and_custom_property_works(tmp_path):
    p = write(tmp_path, fc(feat("X", SQ, prop="NAME_1")))
    with pytest.raises(BoundaryError, match="PROVINSI"):
        Boundaries.from_file(p)
    assert Boundaries.from_file(p, "NAME_1").attribute(0.5, 0.5) == "X"


def test_loader_never_raises_and_reports_status(tmp_path):
    assert load_boundaries(mk_settings(tmp_path)) == (None, "disabled")  # conftest default: legacy tests keep it off
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(tmp_path / "nope.geojson"))
    assert load_boundaries(s) == (None, "missing")
    bad = write(tmp_path, "garbage")
    b, st = load_boundaries(mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(bad)))
    assert b is None and st.startswith("invalid:")
    ok, st = load_boundaries(mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(SYN)))
    assert ok is not None and st == "ok"


# ---------------- real 38-province file qualification ----------------
@needs_real
def test_real_file_structure():
    b = Boundaries.from_file(REAL)
    assert len(b.names) == 38 and len(set(b.names)) == 38
    assert {"Papua Selatan", "Papua Tengah", "Papua Pegunungan", "Papua Barat Daya", "DKI Jakarta", "Kalimantan Utara"} <= set(b.names)
    assert b.version.endswith("97f23f73") and b.repaired == 2  # pinned dataset: 2 self-intersecting features repaired in memory


@needs_real
def test_real_control_points_no_wrong_province_and_misses_are_only_coastal():
    b = Boundaries.from_file(REAL)
    got = b.attribute_many([(la, lo) for _, la, lo, _, _ in CONTROL_POINTS])
    wrong = [(n, g) for (n, _, _, e, _), g in zip(CONTROL_POINTS, got) if g is not None and g != e]
    miss = [n for (n, _, _, e, c), g in zip(CONTROL_POINTS, got) if g is None]
    assert wrong == []                                     # a wrong province would be a real error
    assert sorted(miss) == ["Ambon", "Bengkulu", "Jayapura"]  # known coastal simplification misses (0.1-2.4 km)
    assert sum(g is not None for g in got) == 38 and len(CONTROL_POINTS) == 41


@needs_real
def test_real_open_sea_unmatched_even_with_5km_snap_and_snap_fixes_coastal_misses():
    sea = [(la, lo) for _, la, lo in OPEN_SEA]
    assert Boundaries.from_file(REAL).attribute_many(sea) == [None] * 5
    snap = Boundaries.from_file(REAL, snap_km=5)
    assert snap.attribute_many(sea) == [None] * 5          # nearest sea point is 45 km from land
    got = snap.attribute_many([(la, lo) for _, la, lo, _, _ in CONTROL_POINTS])
    assert [g == e for (_, _, _, e, _), g in zip(CONTROL_POINTS, got)].count(True) == 41  # all 41 correct with 5 km tolerance


def test_missing_real_file_means_unavailable_not_broken(tmp_path):
    s = mk_settings(tmp_path, provinces_enabled=True, province_geojson=str(tmp_path / "absent.geojson"))
    from fastapi.testclient import TestClient
    from app.main import create_app
    c = TestClient(create_app(s))
    assert c.get("/api/health").json()["provinces"]["status"] == "missing"
    assert c.get("/api/summary").json()["provinces_attributed"] is None
    assert c.get("/api/boundaries/provinces").status_code == 404
