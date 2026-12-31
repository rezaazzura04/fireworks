"""P3.2a geometry validation tooling. SYNTHETIC GeoJSON built in tmp_path; no real boundary data."""
import hashlib
import json
import os

import pytest

from geo import geometry_validation as gv
from scripts import validate_geometry

SQ = {"type": "Polygon", "coordinates": [[[95, 4], [96, 4], [96, 5], [95, 5], [95, 4]]]}
SQ2 = {"type": "Polygon", "coordinates": [[[97, 4], [98, 4], [98, 5], [97, 5], [97, 4]]]}
BOWTIE_EQUAL_LOBES = {"type": "Polygon", "coordinates": [[[0, 0], [4, 2], [4, 0], [0, 2], [0, 0]]]}               # self-intersection, shoelace area 0
BOWTIE_UNEQUAL = {"type": "Polygon", "coordinates": [[[0, 0], [10, 5], [10, 0], [0, 1], [0, 0]]]}                  # self-intersection, lobes of different size
TINY_BOWTIE = {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [5.002, 10], [5.0, 10.002], [5.001, 9.998], [5.003, 10.002], [0, 10], [0, 0]]]}
MULTI = {"type": "MultiPolygon", "coordinates": [SQ["coordinates"], SQ2["coordinates"]]}
EMPTY = {"type": "Polygon", "coordinates": []}


def feat(name, geom, code=None):
    return {"type": "Feature", "properties": {"PROVINSI": name, **({"KODE_PROV": code} if code is not None else {})}, "geometry": geom}


def fc(*feats, crs=None):
    d = {"type": "FeatureCollection", "features": list(feats)}
    if crs:
        d["crs"] = crs
    return d


def write(tmp_path, obj, name="in.geojson"):
    p = tmp_path / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def run(obj, **kw):
    return gv.analyze(obj, input_name="t.geojson", input_sha256="0" * 64, name_prop=kw.pop("name_prop", "PROVINSI"), **kw)


def check(rep, cid):
    return next(c for c in rep["checks"] if c["id"] == cid)


def test_valid_polygon_and_multipolygon_pass_with_counts():
    rep = run(fc(feat("Aceh", SQ), feat("Bali", MULTI)))
    assert rep["result"] == "PASS" and rep["counts"]["features"] == 2 and rep["counts"]["vertices"] == 5 + 10
    assert rep["counts"]["geometry_types"] == {"MultiPolygon": 1, "Polygon": 1} and rep["counts"]["invalid"] == 0
    assert rep["crs"]["status"] == "ASSUMED_WGS84_LONLAT" and "assumed" in rep["crs"]["datum_assumption"].lower()


def test_self_intersection_is_reported_with_its_kind_and_the_repair_is_a_separate_object():
    rep = run(fc(feat("Aceh", SQ), feat("Bali", BOWTIE_UNEQUAL)))
    bad = rep["features"][1]
    assert bad["valid"] is False and bad["problem_kind"] == "Self-intersection" and "Self-intersection[" in bad["invalid_reason"]
    assert bad["geometry_type"] == "Polygon"                         # the ORIGINAL type is kept
    r = bad["repair"]
    assert r["repaired_valid"] is True and r["repaired_geometry_type"] in ("MultiPolygon", "Polygon") and r["method"] == "shapely.make_valid"
    assert rep["features"][0]["repair"] is None and check(rep, "all_geometries_valid")["status"] == "WARN"


def test_area_before_and_after_repair_are_measured_and_an_equal_lobes_bowtie_has_an_undefined_change():
    unequal = run(fc(feat("Aceh", BOWTIE_UNEQUAL)))["features"][0]["repair"]
    assert unequal["area_original_km2"] > 0 and unequal["area_repaired_km2"] > unequal["area_original_km2"] and abs(unequal["area_change_pct"]) > 1
    equal = run(fc(feat("Aceh", BOWTIE_EQUAL_LOBES)))["features"][0]["repair"]
    assert equal["area_original_km2"] == 0 and equal["area_change_pct"] is None and equal["exceeds_max_area_change"] is True


def test_a_repair_that_changes_the_area_significantly_fails_the_check_and_a_tiny_one_passes():
    big = run(fc(feat("Aceh", BOWTIE_UNEQUAL)), max_area_change_pct=0.1)
    assert big["result"] == "FAIL" and check(big, "repair_area_change_within_limit")["status"] == "FAIL"
    assert run(fc(feat("Aceh", BOWTIE_UNEQUAL)), max_area_change_pct=1000.0)["result"] == "PASS"
    tiny = run(fc(feat("Aceh", TINY_BOWTIE)), max_area_change_pct=0.1)
    assert abs(tiny["features"][0]["repair"]["area_change_pct"]) < 0.001 and tiny["result"] == "PASS"


def test_empty_and_null_geometries_are_detected():
    rep = run(fc(feat("Aceh", SQ), feat("Bali", EMPTY), {"type": "Feature", "properties": {"PROVINSI": "Banten"}, "geometry": None}))
    assert rep["counts"]["empty_or_null"] == 2 and check(rep, "no_empty_or_null_geometry")["status"] == "FAIL" and rep["result"] == "FAIL"
    assert rep["features"][1]["empty"] is True and rep["features"][2]["null_geometry"] is True


def test_unreadable_geometry_is_reported_not_raised():
    rep = run(fc(feat("Aceh", {"type": "Polygon", "coordinates": "nonsense"})))
    assert rep["features"][0]["unreadable"] is True and rep["result"] == "FAIL"


@pytest.mark.parametrize("crs, status", [
    (None, "ASSUMED_WGS84_LONLAT"),
    ({"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}, "DECLARED_WGS84_LONLAT"),
    ({"type": "name", "properties": {"name": "EPSG:4326"}}, "DECLARED_WGS84_LONLAT"),
    ({"type": "name", "properties": {"name": "EPSG:32750"}}, "UNKNOWN_OR_UNSUPPORTED_CRS"),
    ({"type": "name", "properties": {}}, "UNKNOWN_OR_UNSUPPORTED_CRS"),
    ("garbage", "UNKNOWN_OR_UNSUPPORTED_CRS")])
def test_crs_declared_assumed_and_unknown(crs, status):
    rep = run(fc(feat("Aceh", SQ), crs=crs))
    assert rep["crs"]["status"] == status
    assert (rep["result"] == "PASS") == (status != "UNKNOWN_OR_UNSUPPORTED_CRS")
    if status == "UNKNOWN_OR_UNSUPPORTED_CRS":
        assert check(rep, "crs_supported")["status"] == "FAIL" and "reproject" in rep["crs"]["datum_assumption"]


def test_projected_coordinates_without_a_crs_member_are_not_accepted_as_lonlat():
    far = {"type": "Polygon", "coordinates": [[[500000, 9000000], [500100, 9000000], [500100, 9000100], [500000, 9000000]]]}
    rep = run(fc(feat("Aceh", far)))
    assert rep["crs"]["status"] == "ASSUMED_BUT_COORDINATES_OUT_OF_RANGE" and rep["result"] == "FAIL"


def test_require_declared_crs_turns_the_missing_member_into_a_failure():
    assert run(fc(feat("Aceh", SQ)), require_declared_crs=True)["result"] == "FAIL"


def test_duplicate_features_names_and_resolved_codes_are_detected():
    rep = run(fc(feat("Aceh", SQ), feat("Aceh", SQ), feat("Provinsi Aceh", SQ2), feat("Bali", SQ)))
    assert check(rep, "no_duplicate_geometries")["status"] == "FAIL" and rep["duplicates"]["geometry_groups"] == 1
    assert rep["duplicates"]["names"] == ["aceh"] and rep["duplicates"]["resolved_codes"] == ["11"]
    assert check(rep, "no_duplicate_names")["status"] == "FAIL" and check(rep, "no_duplicate_resolved_codes")["status"] == "FAIL"


def test_unresolvable_ambiguous_and_missing_names_are_flagged_per_feature():
    rep = run(fc(feat("Nusa Tenggara", SQ), feat("Atlantis", SQ2), feat(None, MULTI)))
    assert check(rep, "all_names_resolve_to_one_province")["status"] == "FAIL"
    assert [f["name_resolution"]["status"] for f in rep["features"]] == ["AMBIGUOUS", "UNKNOWN", "INVALID_INPUT"]


def test_the_codes_of_the_file_are_reported_and_never_trusted():
    rep = run(fc(feat("Papua", SQ, "91"), feat("Papua Selatan", SQ2, "91")), code_prop="KODE_PROV")
    assert [m["name"] for m in rep["file_codes_that_disagree_with_the_mapping"]] == ["Papua Selatan"]
    assert rep["file_codes_that_disagree_with_the_mapping"][0]["mapping_code"] == "93"
    assert check(rep, "no_duplicate_codes_in_file")["status"] == "WARN" and rep["result"] == "PASS"


def test_expected_feature_count():
    assert run(fc(feat("Aceh", SQ)), expected_features=38)["result"] == "FAIL"
    assert run(fc(feat("Aceh", SQ)), expected_features=1)["result"] == "PASS"


def test_the_report_is_reproducible_byte_for_byte_and_has_no_timestamp_or_absolute_path(tmp_path):
    p = write(tmp_path, fc(feat("Aceh", SQ), feat("Bali", BOWTIE_UNEQUAL)))
    obj, sha = gv.load_geojson(p)
    a = gv.render_report(gv.analyze(obj, input_name=p.name, input_sha256=sha, name_prop="PROVINSI"))
    b = gv.render_report(gv.analyze(obj, input_name=p.name, input_sha256=sha, name_prop="PROVINSI"))
    assert a == b and str(tmp_path) not in a and sha in a
    assert sha == hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------- CLI: read-only on the source, exit codes ----------------
def test_cli_exit_codes_and_the_source_is_never_modified(tmp_path, capsys):
    good = write(tmp_path, fc(feat("Aceh", SQ)), "good.geojson")
    bad = write(tmp_path, fc(feat("Aceh", BOWTIE_UNEQUAL)), "bad.geojson")
    garbage = tmp_path / "garbage.geojson"
    garbage.write_text("not json", encoding="utf-8")
    notfc = write(tmp_path, {"type": "Feature"}, "notfc.geojson")
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in (good, bad, garbage, notfc)}
    assert validate_geometry.main([str(good), "--name-prop", "PROVINSI"]) == 0
    assert validate_geometry.main([str(bad), "--name-prop", "PROVINSI"]) == 1
    assert validate_geometry.main([str(garbage)]) == 2
    assert validate_geometry.main([str(notfc)]) == 2
    assert validate_geometry.main([str(tmp_path / "missing.geojson")]) == 2
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in (good, bad, garbage, notfc)} == before
    capsys.readouterr()


def test_cli_report_is_written_elsewhere_and_never_over_the_source(tmp_path):
    good = write(tmp_path, fc(feat("Aceh", SQ)), "good.geojson")
    out = tmp_path / "rep.json"
    assert validate_geometry.main([str(good), "--name-prop", "PROVINSI", "--report", str(out)]) == 0
    assert json.loads(out.read_text())["result"] == "PASS"
    assert validate_geometry.main([str(good), "--report", str(good)]) == 2
    assert json.loads(good.read_text())["type"] == "FeatureCollection"          # source intact


def test_repaired_copy_goes_to_a_separate_directory_and_never_overwrites(tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = write(src_dir, fc(feat("Aceh", SQ), feat("Bali", BOWTIE_UNEQUAL)), "b.geojson")
    original = src.read_bytes()
    out_dir = tmp_path / "converted"
    gv.write_repaired_geojson(json.loads(original), out_dir, stem="b", source_path=src)
    written = out_dir / "b.repaired.geojson"
    assert written.exists() and src.read_bytes() == original
    fixed = json.loads(written.read_text())
    from shapely.geometry import shape
    assert all(shape(f["geometry"]).is_valid for f in fixed["features"])
    with pytest.raises(gv.InputError):                                       # existing target
        gv.write_repaired_geojson(json.loads(original), out_dir, stem="b", source_path=src)
    with pytest.raises(gv.InputError):                                       # same directory as the source
        gv.write_repaired_geojson(json.loads(original), src_dir, stem="x", source_path=src)
    assert sorted(p.name for p in src_dir.iterdir()) == ["b.geojson"] and not list(out_dir.glob("*.partial"))


def test_a_failed_conversion_leaves_no_partial_file(tmp_path, monkeypatch):
    src_dir = tmp_path / "s"
    src_dir.mkdir()
    src = write(src_dir, fc(feat("Aceh", SQ)), "c.geojson")
    out_dir = tmp_path / "o"
    monkeypatch.setattr(gv.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("simulated")))
    with pytest.raises(OSError):
        gv.write_repaired_geojson(json.loads(src.read_text()), out_dir, stem="c", source_path=src)
    assert list(out_dir.iterdir()) == []


def test_cli_conversion_flag_writes_only_to_the_output_directory(tmp_path):
    src = write(tmp_path, fc(feat("Aceh", SQ), feat("Bali", TINY_BOWTIE)), "d.geojson")
    out_dir = tmp_path / "conv"
    code = validate_geometry.main([str(src), "--name-prop", "PROVINSI", "--repaired-output-dir", str(out_dir)])
    assert code == 0 and (out_dir / "d.repaired.geojson").exists()
    assert validate_geometry.main([str(src), "--repaired-output-dir", str(tmp_path)]) == 2
