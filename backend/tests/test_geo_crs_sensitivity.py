"""P3.2a.1 sensitivity to CRS / axis order / invalid geometry: the engine and the validator must REFUSE or FLAG a wrongly-referenced or invalid layer, never classify with it.
SYNTHETIC polygons placed where Indonesia is; the same checks were measured on the real legacy file in the evaluation (docs/GEOGRAPHIC_BENCHMARK_RESULTS.md)."""
import json
import math

import pytest

from geo import geometry_validation as gv
from geo.layers import LayerBuildError, LayerProvenance, ProvinceLayer

PROV = LayerProvenance(source="SYNTHETIC", crs="EPSG:4326", datum="d", licence_status="UNKNOWN", origin="SYNTHETIC")
SQ = [[[117.0, -2.0], [119.0, -2.0], [119.0, 0.0], [117.0, 0.0], [117.0, -2.0]]]
BOW = [[[106, -6], [112, 2], [112, -6], [106, 2], [106, -6]]]


def fc(coords, name="Riau", crs=None):
    d = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"PROVINSI": name}, "geometry": {"type": "Polygon", "coordinates": coords}}]}
    if crs:
        d["crs"] = {"type": "name", "properties": {"name": crs}}
    return d


def merc(c):
    return [6378137.0 * math.radians(c[0]), 6378137.0 * math.log(math.tan(math.pi / 4 + math.radians(c[1]) / 2))]


def test_a_web_mercator_copy_is_flagged_by_the_validator_and_refused_by_the_layer_builder():
    projected = [[merc(p) for p in ring] for ring in SQ]
    declared = gv.analyze(fc(projected, crs="EPSG:3857"), input_name="t", input_sha256="0" * 64, name_prop="PROVINSI")
    assert declared["result"] == "FAIL" and declared["crs"]["status"] == "UNKNOWN_OR_UNSUPPORTED_CRS"
    undeclared = gv.analyze(fc(projected), input_name="t", input_sha256="0" * 64, name_prop="PROVINSI")
    assert undeclared["result"] == "FAIL" and undeclared["crs"]["status"] == "ASSUMED_BUT_COORDINATES_OUT_OF_RANGE"
    with pytest.raises(LayerBuildError, match="outside lon/lat range"):
        ProvinceLayer.from_geojson(fc(projected), label="m", provenance=PROV, name_prop="PROVINSI")


def test_swapped_axes_over_indonesia_are_flagged_and_refused():
    swapped = [[[p[1], p[0]] for p in ring] for ring in SQ]
    rep = gv.analyze(fc(swapped), input_name="t", input_sha256="0" * 64, name_prop="PROVINSI")
    assert rep["result"] == "FAIL" and rep["crs"]["status"] == "ASSUMED_BUT_COORDINATES_OUT_OF_RANGE"
    with pytest.raises(LayerBuildError, match="outside lon/lat range"):
        ProvinceLayer.from_geojson(fc(swapped), label="s", provenance=PROV, name_prop="PROVINSI")


def test_a_layer_cannot_declare_a_projected_crs_and_an_invalid_geometry_is_refused_until_repaired():
    with pytest.raises(LayerBuildError, match="EPSG:4326"):
        LayerProvenance(source="s", crs="EPSG:3857", datum="d", licence_status="UNKNOWN")
    with pytest.raises(LayerBuildError, match="invalid geometry"):
        ProvinceLayer.from_geojson(fc(BOW, name="Jambi"), label="b", provenance=PROV, name_prop="PROVINSI")
    rep = gv.analyze(fc(BOW, name="Jambi"), input_name="t", input_sha256="0" * 64, name_prop="PROVINSI")
    assert rep["features"][0]["repair"]["repaired_valid"] is True and rep["features"][0]["problem_kind"] == "Self-intersection"
