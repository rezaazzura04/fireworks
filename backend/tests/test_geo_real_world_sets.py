"""P3.2a.1 real-world case table (geo/real_world_sets.py): integrity, labels, the FROZEN development / acceptance hashes, and the generator (on a SYNTHETIC mini reference set).
The table holds POINTS and LABELS only. Nothing here runs the engine on real layers (none is shipped); the real run is an offline, documented step (docs/GEOGRAPHIC_BENCHMARK_RESULTS.md)."""
import hashlib
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path

import pytest
from shapely.geometry import box, mapping

from geo import evaluation as ev, province_codes
from geo.benchmark_cases import CATEGORIES
from geo import real_world_sets as rws
from scripts import geo_make_real_cases as gen

# Frozen BEFORE any engine run on these cases (21:10 UTC, 2026-11-02; see docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md changelog)
FROZEN_FILE_SHA256 = "8dc41756dedde2c1881eb31605c44fcecace4394c094cb2bc99ffff8b30fbef3"
FROZEN_DEV_SHA256 = "c6a28dc92b130878369694f43e8c2f932d715a3bc347727f3dbd872139530a15"
FROZEN_ACC_SHA256 = "7adabf19ee0a8fb621dad4f468847ff3ba49daec6c9df7faaa4004ce1716d323"
INDEPENDENCE = {"SECONDARY_ATTRIBUTE", "MARGIN_BASED", "SELF_REFERENCE", "UNSCORED_STRESS", "BY_DEFINITION"}


def rows():
    return [dict(zip(rws.COLUMNS, r)) for r in rws.ROWS]


def canon(rs):
    return json.dumps([[r["id"], repr(r["lat"]), repr(r["lon"]), r["category"], r["truth_kind"], r["truth_country"], list(r["expected_provinces"]), r["independence"]]
                       for r in sorted(rs, key=lambda r: r["id"])], sort_keys=True)


def test_the_table_file_is_the_frozen_one():
    assert hashlib.sha256(Path(rws.__file__).read_bytes()).hexdigest() == FROZEN_FILE_SHA256, "the case table changed: record why in the changelog of docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md and re-freeze"


def test_development_and_acceptance_hashes_are_frozen_and_the_split_is_disjoint():
    rs = rows()
    dev, acc = [r for r in rs if r["split"] == "development"], [r for r in rs if r["split"] == "acceptance"]
    assert hashlib.sha256(canon(dev).encode()).hexdigest() == FROZEN_DEV_SHA256 and hashlib.sha256(canon(acc).encode()).hexdigest() == FROZEN_ACC_SHA256
    assert (len(rs), len(dev), len(acc)) == (742, 403, 339) and not {r["id"] for r in dev} & {r["id"] for r in acc}
    assert not {(r["lat"], r["lon"]) for r in dev if r["truth_kind"]} & {(r["lat"], r["lon"]) for r in acc if r["truth_kind"]}


def test_rows_are_well_formed_labelled_and_unique():
    rs = rows()
    assert len({r["id"] for r in rs}) == len(rs) and len(rws.COLUMNS) == 14
    for r in rs:
        assert r["independence"] in INDEPENDENCE and r["split"] in ("development", "acceptance") and r["truth_source"] and r["coordinate_source"]
        assert r["truth_kind"] in (None, "IDN_LAND", "FOREIGN_LAND", "WATER", "INVALID")
        assert (r["truth_kind"] is None) == (r["independence"] == "UNSCORED_STRESS")
        if r["truth_kind"] == "IDN_LAND" and r["expected_provinces"]:
            assert all(c in province_codes.BY_CODE for c in r["expected_provinces"])
        if not (isinstance(r["lat"], float) and math.isfinite(r["lat"]) and math.isfinite(r["lon"]) and abs(r["lat"]) <= 90 and abs(r["lon"]) <= 180):
            assert r["category"] == "invalid_coordinates"


def test_categories_are_the_required_ones_and_every_scored_group_is_labelled_for_what_it_is():
    rs = rows()
    cats = {r["category"] for r in rs if not r["category"].startswith("stress_")}
    assert {"inland", "coastal", "small_island", "provincial_border", "sea", "invalid_coordinates", "neighbour_land"} <= cats and cats <= set(CATEGORIES) | {"neighbour_land", "border_foreign"}
    for r in rs:
        if r["independence"] == "SELF_REFERENCE":
            assert r["category"] == "provincial_border" and "derived from the layer under test" in r["truth_source"] and r["confidence"] == "NONE"
        if r["independence"] == "SECONDARY_ATTRIBUTE":
            assert r["id"].startswith("ne512-") and "attribute" in r["truth_source"] and r["confidence"] == "MEDIUM"
        if r["independence"] == "MARGIN_BASED":
            assert r["category"] == "sea" and "50 km" in r["truth_source"]
        if r["independence"] == "UNSCORED_STRESS":
            assert r["truth_kind"] is None and "UNKNOWN" in r["truth_source"] and r["confidence"] == "NONE"


def test_edition_conflicting_provinces_carry_a_set_of_codes_not_a_single_one():
    for r in rows():
        n = r["truth_source"]
        if "ADM1NAME='Papua'" in n:
            assert set(r["expected_provinces"]) == {"91", "93", "94", "95"}
        if "ADM1NAME='Irian Jaya Barat'" in n:
            assert set(r["expected_provinces"]) == {"92", "96"}
        if "ADM1NAME='Kalimantan Timur'" in n:
            assert set(r["expected_provinces"]) == {"64", "65"}
    assert gen.ADM1_EDITION_SETS == {"Papua": ("91", "93", "94", "95"), "Irian Jaya Barat": ("92", "96"), "Kalimantan Timur": ("64", "65")}


def test_the_table_contains_no_geometry_and_the_module_has_no_imports():
    import ast
    src = Path(rws.__file__).read_text(encoding="utf-8")
    assert not [n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert "POLYGON ((" not in src.upper() and '"coordinates"' not in src and "MultiPolygon" not in src and len(src) < 400_000


# ---------------- generator on a SYNTHETIC mini reference set ----------------
def feat(geom, **props):
    return {"type": "Feature", "properties": props, "geometry": mapping(geom)}


def write(d: Path, rel: str, feats):
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")


@pytest.fixture()
def mini(tmp_path):
    idn, png, mys, brn, tls = box(100, -6, 112, 2), box(112, -6, 116, 2), box(100, 2, 112, 4), box(112, 2, 113, 3), box(117, -9, 118, -8)
    write(tmp_path, "ne511/ne_10m_admin_0_countries.geojson", [feat(g, ADM0_A3=c) for c, g in (("IDN", idn), ("PNG", png), ("MYS", mys), ("BRN", brn), ("TLS", tls))])
    write(tmp_path, "ne511/ne_10m_land.geojson", [feat(g, featurecla="Land") for g in (idn, png, mys, brn, tls)])
    places = []
    for i, (lon, lat, c, adm1) in enumerate([(102, -3, "IDN", "Riau"), (108, 0, "IDN", "Jambi"), (111, -5, "IDN", "Jambi"), (105, 1, "IDN", "Papua"), (114, -3, "PNG", ""), (115, 0, "PNG", ""), (106, 3, "MYS", ""),
                                             (112.5, 2.5, "BRN", ""), (117.5, -8.5, "TLS", ""), (103, -2, "IDN", "Riau"), (109, -4, "IDN", "Jambi"), (101, 1, "IDN", "Riau")]):
        places.append({"type": "Feature", "properties": {"NE_ID": 1000 + i, "NAME": f"P{i}", "ADM0_A3": c, "ADM1NAME": adm1}, "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    write(tmp_path, "ne512/ne_10m_populated_places.geojson", places)
    write(tmp_path, "legacy/indonesia-38-provinces.geojson", [feat(box(100, -6, 106, 2), PROVINSI="Riau", KODE_PROV="14"), feat(box(106, -6, 112, 2), PROVINSI="Jambi", KODE_PROV="15")])
    return tmp_path


def test_generator_is_deterministic_offline_and_labels_every_stratum(mini, tmp_path, capsys):
    out1, out2 = tmp_path / "a.py", tmp_path / "b.py"
    assert gen.main(["--data-dir", str(mini), "--out", str(out1)]) == 0 and gen.main(["--data-dir", str(mini), "--out", str(out2)]) == 0
    assert out1.read_bytes() == out2.read_bytes()
    spec = importlib.util.spec_from_file_location("mini_sets", out1)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    rs = [dict(zip(m.COLUMNS, r)) for r in m.ROWS]
    assert {r["independence"] for r in rs} == INDEPENDENCE
    assert [r["id"] for r in rs] == sorted(r["id"] for r in rs)
    places = [r for r in rs if r["independence"] == "SECONDARY_ATTRIBUTE"]
    assert len(places) == 12 and {r["truth_country"] for r in places} == {"IDN", "PNG", "MYS", "BRN", "TLS"}
    assert next(r for r in places if r["name"] == "P3")["expected_provinces"] == ("91", "93", "94", "95")                    # 'Papua' keeps the edition SET
    assert next(r for r in places if r["name"] == "P0")["expected_provinces"] == ("14",)
    edge = [r for r in rs if r["independence"] == "SELF_REFERENCE"]
    assert len(edge) == 1 and edge[0]["expected_provinces"] == ("14", "15") and abs(edge[0]["lon"] - 106.0) < 1e-3
    sea = [r for r in rs if r["category"] == "sea"]
    assert len(sea) == 80 and {r["split"] for r in sea} == {"development", "acceptance"}
    assert any(r["category"].startswith("stress_foreign_side_0_3km_PNG") for r in rs) and any(r["category"].startswith("stress_idn_side_0_3km_MYS") for r in rs)
    assert sum(1 for r in rs if r["independence"] == "UNSCORED_STRESS") > 100 and len({r["id"] for r in rs}) == len(rs)
    capsys.readouterr()


def test_generator_reads_only_the_given_directory_and_writes_only_the_output(mini, tmp_path):
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in mini.rglob("*.geojson")}
    out = tmp_path / "out" / "x.py"
    out.parent.mkdir()
    gen.main(["--data-dir", str(mini), "--out", str(out)])
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in mini.rglob("*.geojson")} == before and [p.name for p in out.parent.iterdir()] == ["x.py"]


def test_the_sampled_sea_points_are_far_from_land_in_a_projection_free_check(mini, tmp_path):
    out = tmp_path / "s.py"
    gen.main(["--data-dir", str(mini), "--out", str(out)])
    spec = importlib.util.spec_from_file_location("s_sets", out)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    from geo.geodesy import distance_to_geometry_m
    land = __import__("shapely").ops.unary_union([box(100, -6, 112, 2), box(112, -6, 116, 2), box(100, 2, 112, 4), box(112, 2, 113, 3), box(117, -9, 118, -8)])
    for r in (dict(zip(m.COLUMNS, x)) for x in m.ROWS):
        if r["category"] == "sea":
            assert distance_to_geometry_m(r["lat"], r["lon"], land) >= 49_000       # ellipsoidal check of a selection made in a local spherical plane: tolerance 2%
