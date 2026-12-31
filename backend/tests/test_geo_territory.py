"""P3.2a territorial classification engine: every class, every precedence step, boundaries between classes, ambiguity, missing layers, versions, invalid coordinates.
ALL SYNTHETIC (geo/synthetic.py: invented geometry). Tolerance values below are TEST INPUTS, not adopted values. Says nothing about real-world accuracy."""
import json
import math

import pytest
from shapely.geometry import box

from geo import territory as T
from geo.layers import LandFeature, LandLayer, LayerBuildError, LayerProvenance, LayerSet, ProvinceFeature, ProvinceLayer
from tests.geo_fixtures import PARAMS, PROV, make_layers, syn


def cls(lat, lon, layers=None, params=PARAMS, **kw):
    return T.classify_point(lat, lon, layers if layers is not None else syn(), params, **kw)


# ---------------- the seven classes ----------------
def test_in_province():
    r = cls(0.5, 110.3)
    assert (r.territory_class, r.precedence_step, r.province_code, r.attribution_method, r.country_code, r.land_flag) == (T.IN_PROVINCE, 4, "SYN-A", "polygon", "IDN", True)


def test_idn_land_near_province_reports_evidence_but_assigns_no_province():
    r = cls(-0.01, 110.5)
    assert r.territory_class == T.IDN_LAND_NEAR_PROVINCE and r.precedence_step == 5
    assert r.province_code is None and r.attribution_method == "none" and "province_not_assigned_by_tolerance" in r.flags
    assert r.nearest_province_code == "SYN-A" and r.nearest_province_distance_m == pytest.approx(1105.7, abs=1.0) and r.second_province_distance_m > 50000


@pytest.mark.parametrize("lat, lon", [(0.5, 113.1), (-0.049, 110.43)])
def test_idn_land_unassigned_when_no_province_is_within_the_window(lat, lon):
    r = cls(lat, lon)
    assert r.territory_class == T.IDN_LAND_UNASSIGNED and r.province_code is None and r.nearest_province_distance_m > PARAMS.t_land_m


def test_foreign_land():
    r = cls(0.2, 112.6)
    assert r.territory_class == T.FOREIGN_LAND and r.country_code == "ZZF" and r.province_code is None and r.precedence_step == 6


def test_water_unspecified_carries_no_jurisdiction_claim():
    r = cls(3.0, 111.0)
    assert r.territory_class == T.WATER_UNSPECIFIED and r.precedence_step == 7 and r.land_flag is False and r.province_code is None
    assert r.maritime_zones is None and "maritime_zone_not_evaluated" in r.flags


def test_coastal_ambiguous_and_unknown_exist_and_are_reached():
    assert cls(1.005, 110.5).territory_class == T.COASTAL_AMBIGUOUS
    assert cls(0.0, 0.0).territory_class == T.UNKNOWN


def test_there_are_exactly_seven_classes_and_every_one_is_reached_by_this_file():
    reached = {cls(0.5, 110.3).territory_class, cls(-0.01, 110.5).territory_class, cls(0.5, 113.1).territory_class, cls(0.2, 112.6).territory_class,
               cls(3.0, 111.0).territory_class, cls(1.005, 110.5).territory_class, cls(0.0, 0.0).territory_class}
    assert reached == set(T.CLASSES) and len(T.CLASSES) == 7


# ---------------- L3 / L4 separation ----------------
def test_maritime_zone_comes_only_from_L3_and_never_from_province_polygons():
    with_l3 = cls(3.0, 111.0, syn(l3=True))
    assert with_l3.territory_class == T.WATER_UNSPECIFIED and with_l3.maritime_zones == ("SYN_ZONE_1",) and "maritime_zone_not_evaluated" not in with_l3.flags
    outside = cls(-5.0, 100.0, syn(l3=True))
    assert outside.maritime_zones == ()
    over_water_province = cls(1.55, 111.05, syn(l3=True))           # province SYN-E lies over open water: still no zone, still no water claim
    assert over_water_province.territory_class == T.IN_PROVINCE and over_water_province.maritime_zones is None


def test_adding_L3_or_L4_never_changes_a_class_without_a_stated_reason():
    base = {(la, lo): cls(la, lo).territory_class for la, lo in [(3.0, 111.0), (0.5, 110.3), (0.2, 112.6), (-0.01, 110.5), (1.005, 110.5)]}
    for (la, lo), c in base.items():
        assert cls(la, lo, syn(l3=True)).territory_class == c


def test_the_water_mask_L4_turns_a_land_claim_into_ambiguity_never_into_water():
    inside_lake = cls(0.25, 110.65, syn(l4=True))
    assert cls(0.25, 110.65).territory_class == T.IN_PROVINCE
    assert (inside_lake.territory_class, inside_lake.ambiguity_reason, inside_lake.precedence_step) == (T.COASTAL_AMBIGUOUS, "land_water_layer_disagreement", 4)
    assert inside_lake.province_code is None
    pond = cls(-0.01, 110.25, syn(l4=True))
    assert (pond.territory_class, pond.ambiguity_reason, pond.precedence_step) == (T.COASTAL_AMBIGUOUS, "land_water_layer_disagreement", 5)


# ---------------- boundaries between classes (tolerance edges) ----------------
def test_shoreline_window_edge_water_versus_ambiguous():
    d = cls(1.005, 110.5).evidence["distance_to_l2_land_m"]
    assert d == pytest.approx(552.9, abs=1.0)
    assert cls(1.005, 110.5, params=T.Parameters(t_coast_m=d - 1.0)).territory_class == T.WATER_UNSPECIFIED
    assert cls(1.005, 110.5, params=T.Parameters(t_coast_m=d + 1.0)).territory_class == T.COASTAL_AMBIGUOUS
    assert cls(1.005, 110.5, params=T.Parameters(t_coast_m=d + 1.0)).ambiguity_reason == "shoreline"


def test_near_province_window_edge():
    d = cls(-0.01, 110.5).nearest_province_distance_m
    assert cls(-0.01, 110.5, params=T.Parameters(t_land_m=d + 1, t_gap_m=500)).territory_class == T.IDN_LAND_NEAR_PROVINCE
    assert cls(-0.01, 110.5, params=T.Parameters(t_land_m=d - 1, t_gap_m=500)).territory_class == T.IDN_LAND_UNASSIGNED


def test_border_window_edge_and_the_point_is_never_made_indonesian():
    d = cls(0.2, 112.025).evidence["distance_to_domestic_land_m"]
    assert d == pytest.approx(2783, abs=5)
    near = cls(0.2, 112.025)
    assert (near.territory_class, near.ambiguity_reason, near.precedence_step) == (T.COASTAL_AMBIGUOUS, "border", 6)
    assert cls(0.2, 112.025, params=T.Parameters(t_border_m=d - 1)).territory_class == T.FOREIGN_LAND
    assert cls(0.2, 112.025, params=T.Parameters()).territory_class == T.FOREIGN_LAND


def test_a_point_one_nanodegree_either_side_of_a_province_edge():
    inside = cls(0.5, 111.0 - 1e-9)
    assert (inside.territory_class, inside.province_code, inside.flags) == (T.IN_PROVINCE, "SYN-A", ())
    on = cls(0.5, 111.0)
    assert (on.province_code, on.flags) == ("SYN-A", ("on_boundary",))                       # lowest code wins, flagged
    assert cls(0.5, 111.0 + 1e-9).province_code == "SYN-B"
    top = cls(1.0, 110.5)
    assert top.territory_class == T.IN_PROVINCE                                               # boundary-inclusive
    assert cls(1.0 + 1e-9, 110.5).territory_class == T.COASTAL_AMBIGUOUS                      # outside by 1e-9 degree: not silently inside, not water


def test_a_point_exactly_on_a_vertex_of_two_provinces():
    r = cls(0.0, 111.0)
    assert r.territory_class == T.IN_PROVINCE and r.province_code == "SYN-A" and "on_boundary" in r.flags


# ---------------- ambiguity ----------------
def test_province_tie_is_ambiguous_not_arbitrary():
    r = cls(2.01, 110.005)
    assert (r.territory_class, r.ambiguity_reason, r.precedence_step) == (T.COASTAL_AMBIGUOUS, "province_tie", 5)
    assert r.province_code is None and {r.nearest_province_code, r.second_province_code} == {"SYN-F", "SYN-G"}
    assert abs(r.second_province_distance_m - r.nearest_province_distance_m) < PARAMS.t_gap_m
    assert cls(2.01, 110.005, params=T.Parameters(t_land_m=3000, t_gap_m=0.0)).territory_class == T.IDN_LAND_NEAR_PROVINCE


def test_a_province_polygon_over_foreign_land_is_a_disagreement_not_an_indonesian_point():
    r = cls(0.55, 112.03)
    assert (r.territory_class, r.ambiguity_reason, r.precedence_step, r.province_code) == (T.COASTAL_AMBIGUOUS, "border_disagreement", 4, None)
    assert r.country_code == "ZZF"


def test_overlapping_countries_in_the_land_layer_are_ambiguous():
    layers = make_layers({"P1": box(0, 0, 1, 1)}, [box(0, 0, 2, 2)], [("ZZF", box(1.5, 0, 3, 2))])
    r = cls(1.0, 1.7, layers)
    assert (r.territory_class, r.ambiguity_reason, r.precedence_step) == (T.COASTAL_AMBIGUOUS, "land_layer_overlap", 3)
    assert r.evidence["countries_covering"] == ["IDN", "ZZF"]


@pytest.mark.parametrize("lat, lon, params, flag", [
    (1.005, 111.5, PARAMS, "polygon_over_water"), (1.005, 111.5, T.Parameters(t_coast_m=100.0), "polygon_over_water_far"),
    (1.005, 111.5, T.Parameters(), "polygon_over_water_unclassified"), (1.55, 111.05, PARAMS, "polygon_over_water_far")])
def test_a_province_polygon_over_water_stays_in_province_with_a_quality_flag(lat, lon, params, flag):
    r = cls(lat, lon, params=params)
    assert r.territory_class == T.IN_PROVINCE and r.province_code and flag in r.flags and r.land_flag is False


# ---------------- unset tolerances: nothing is adopted by default ----------------
def test_default_parameters_adopt_nothing_and_abstain_rather_than_guess():
    p = T.Parameters()
    assert p.as_dict() == {"t_land_m": None, "t_coast_m": None, "t_border_m": None, "t_gap_m": None}
    assert cls(3.0, 111.0, params=p).territory_class == T.COASTAL_AMBIGUOUS and cls(3.0, 111.0, params=p).ambiguity_reason == "shoreline_tolerance_unset"
    r = cls(-0.01, 110.5, params=p)
    assert r.territory_class == T.IDN_LAND_UNASSIGNED and "tolerance_unset:t_land_m" in r.flags
    assert cls(0.5, 110.3, params=p).territory_class == T.IN_PROVINCE


def test_no_tolerance_has_a_default_and_the_p31_candidate_figure_is_not_in_the_engine():
    import dataclasses
    import inspect
    for f in dataclasses.fields(T.Parameters):
        assert f.default is None, f.name
    assert "3000" not in inspect.getsource(T) and "3 km" not in inspect.getsource(T).replace("The 3 km figure of the P3.1 design is NOT in this module", "")
    assert "t_land_m" not in inspect.signature(T.classify_point).parameters


@pytest.mark.parametrize("bad", [-1.0, float("nan"), float("inf"), "3", True])
def test_parameters_reject_nonsense(bad):
    with pytest.raises(ValueError):
        T.Parameters(t_coast_m=bad)


def test_a_tie_rule_is_mandatory_whenever_the_land_window_is_set():
    with pytest.raises(ValueError):
        T.Parameters(t_land_m=3000.0)


# ---------------- UNKNOWN: invalid coordinates, missing layers, versions ----------------
@pytest.mark.parametrize("lat, lon", [(0, 0), (0.0, 0.0), (float("nan"), 110.0), (1.0, float("nan")), (float("inf"), 110.0), (91, 110), (-91.0, 110), (1.0, 181), (1.0, -180.5),
                                      (None, 110.0), ("1.0", 110.0), (1.0, "110"), (True, 110.0), ([1.0], 110.0)])
def test_invalid_coordinates_are_unknown_at_step_one(lat, lon):
    r = cls(lat, lon)
    assert (r.territory_class, r.precedence_step, r.unknown_reason) == (T.UNKNOWN, 1, "invalid_coordinates") and r.province_code is None and r.evidence["detail"]
    json.dumps(r.to_dict(), allow_nan=False)                                # the echoed bad input is JSON-safe


def test_valid_coordinates_at_the_limits_are_not_rejected():
    for la, lo in ((90.0, 180.0), (-90.0, -180.0), (0.0, 1e-9), (1e-9, 0.0)):
        assert cls(la, lo).unknown_reason is None


@pytest.mark.parametrize("kw, reason", [(dict(l1=False), "layer_unavailable:L1"), (dict(l2=False), "layer_unavailable:L2")])
def test_a_missing_required_layer_is_unknown_and_never_falls_back(kw, reason):
    for la, lo in [(0.5, 110.3), (3.0, 111.0), (0.2, 112.6)]:
        r = cls(la, lo, syn(**kw))
        assert (r.territory_class, r.precedence_step, r.unknown_reason) == (T.UNKNOWN, 2, reason) and r.province_code is None
    assert cls(0.5, 110.3, LayerSet()).unknown_reason == "layer_unavailable:L1"


def test_invalid_coordinates_take_precedence_over_missing_layers_and_missing_layers_over_everything_else():
    assert cls(0.0, 0.0, LayerSet()).precedence_step == 1
    assert cls(0.5, 110.3, LayerSet()).precedence_step == 2


def test_layer_versions_are_checked_when_expected_versions_are_given():
    layers = syn(l3=True)
    ok = cls(0.5, 110.3, layers, expected_layer_versions=layers.versions())
    assert ok.territory_class == T.IN_PROVINCE
    wrong = dict(layers.versions(), L2="L2:syn-l2:000000000000")
    r = cls(0.5, 110.3, layers, expected_layer_versions=wrong)
    assert (r.territory_class, r.precedence_step, r.unknown_reason) == (T.UNKNOWN, 2, "layer_version_mismatch:L2")
    assert r.evidence["mismatched_layers"]["L2"]["actual"] == layers.l2.version
    missing_l3 = cls(0.5, 110.3, syn(), expected_layer_versions={"L3": "L3:x:0"})
    assert missing_l3.unknown_reason == "layer_unavailable:L3"


def test_a_layer_that_is_not_what_it_claims_cannot_be_built():
    with pytest.raises(LayerBuildError):
        ProvinceLayer([], label="x", provenance=PROV)
    with pytest.raises(LayerBuildError):
        ProvinceLayer([ProvinceFeature("A", "A", box(0, 0, 1, 1)), ProvinceFeature("A", "A", box(2, 2, 3, 3))], label="x", provenance=PROV)
    bowtie = box(0, 0, 1, 1).__class__([(0, 0), (1, 1), (1, 0), (0, 1)])
    with pytest.raises(LayerBuildError, match="invalid geometry"):
        ProvinceLayer([ProvinceFeature("A", "A", bowtie)], label="x", provenance=PROV)
    with pytest.raises(LayerBuildError, match="domestic"):
        LandLayer([LandFeature("ZZF", box(0, 0, 1, 1))], label="x", provenance=PROV)
    with pytest.raises(LayerBuildError):
        LayerProvenance(source="s", crs="EPSG:32750", datum="d", licence_status="UNKNOWN")
    with pytest.raises(LayerBuildError):
        LayerProvenance(source="s", crs="EPSG:4326", datum="d", licence_status="")
    with pytest.raises(LayerBuildError, match="outside lon/lat range"):
        ProvinceLayer([ProvinceFeature("A", "A", box(0, 0, 500, 1))], label="x", provenance=PROV)


def test_province_codes_of_a_layer_come_from_the_name_mapping_not_from_the_file():
    obj = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"PROVINSI": "Papua Selatan", "KODE_PROV": "91"}, "geometry": {"type": "Polygon", "coordinates": [[[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]]]}},
        {"type": "Feature", "properties": {"PROVINSI": "Papua Barat Daya", "KODE_PROV": "92"}, "geometry": {"type": "Polygon", "coordinates": [[[3, 1], [4, 1], [4, 2], [3, 2], [3, 1]]]}}]}
    layer = ProvinceLayer.from_geojson(obj, label="t", provenance=PROV, name_prop="PROVINSI")
    assert [f.code for f in layer.features] == ["93", "96"]
    bad = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"PROVINSI": "Nusa Tenggara"}, "geometry": obj["features"][0]["geometry"]},
                                                    {"type": "Feature", "properties": {"PROVINSI": "Atlantis"}, "geometry": obj["features"][1]["geometry"]}]}
    with pytest.raises(LayerBuildError) as e:
        ProvinceLayer.from_geojson(bad, label="t", provenance=PROV, name_prop="PROVINSI")
    assert "AMBIGUOUS" in str(e.value) and "UNKNOWN" in str(e.value)                       # every problem is reported, not only the first


# ---------------- provenance, versions, reasons, serialisation ----------------
def test_every_result_records_rule_version_layer_versions_parameters_and_reasons():
    layers = syn(l3=True, l4=True)
    r = cls(0.5, 110.3, layers)
    assert r.rules_version == T.RULES_VERSION and r.layer_set_version.startswith("ls-") and r.reasons and r.precedence_step == 4
    roles = {row[0]: row for row in r.layers}
    assert set(roles) == {"L1", "L2", "L3", "L4"} and all(roles[k][1] == layers.versions()[k] for k in roles) and roles["L1"][3] == "NOT_APPLICABLE_SYNTHETIC"
    assert r.parameters == PARAMS.as_dict()
    d = r.to_dict()
    json.dumps(d, allow_nan=False)
    assert d["layer_set_version"] == r.layer_set_version and d["layers"][0][0] == "L1"


def test_a_layer_set_without_optional_layers_records_them_as_absent():
    r = cls(0.5, 110.3)
    assert [(row[0], row[1]) for row in r.layers if row[0] in ("L3", "L4")] == [("L3", None), ("L4", None)]


def test_the_layer_set_version_depends_on_layer_content_and_on_the_parameters():
    a, b = syn(), syn()
    assert a.version_with(PARAMS.fingerprint()) == b.version_with(PARAMS.fingerprint())
    assert a.version_with(PARAMS.fingerprint()) != a.version_with(T.Parameters().fingerprint())
    shifted = make_layers({"SYN-A": box(110, 0, 111.001, 1)}, [box(109.98, -0.02, 112, 1.0)], [("ZZF", box(112.02, -0.02, 113, 1.0))])
    assert shifted.l1.version != a.l1.version and shifted.version_with("x") != a.version_with("x")


def test_synthetic_layers_declare_themselves_synthetic_and_unlicensed():
    for d in syn(l3=True, l4=True).provenance():
        assert d["provenance"]["origin"] == "SYNTHETIC" and "invented" in d["provenance"]["source"]


def test_a_layer_with_a_single_province_and_a_single_land_polygon_works():
    """Regression: found while writing the property tests (ranking assumed at least two candidates)."""
    layers = make_layers({"ONLY": box(0, 0, 1, 1)}, [box(-0.5, -0.5, 1.5, 1.5)], [("ZZF", box(2, 0, 3, 1))])
    assert cls(0.5, 0.5, layers).territory_class == T.IN_PROVINCE
    near = cls(-0.01, 0.5, layers)
    assert near.territory_class == T.IDN_LAND_NEAR_PROVINCE and near.second_province_code is None and near.second_province_distance_m is None
    assert cls(0.5, 2.5, layers).territory_class == T.FOREIGN_LAND
    assert cls(5.0, 5.0, layers).territory_class == T.WATER_UNSPECIFIED


def test_expected_none_for_an_absent_optional_layer_is_not_a_missing_layer():
    """Regression: found by the version test (an expected version of None for L4 was reported as layer_unavailable)."""
    layers = syn()
    assert cls(0.5, 110.3, layers, expected_layer_versions=layers.versions()).territory_class == T.IN_PROVINCE
    r = cls(0.5, 110.3, layers, expected_layer_versions={"L4": None, "L3": None})
    assert r.territory_class == T.IN_PROVINCE
    r = cls(0.5, 110.3, syn(l4=True), expected_layer_versions={"L4": None})
    assert (r.territory_class, r.unknown_reason) == (T.UNKNOWN, "layer_version_mismatch:L4")
