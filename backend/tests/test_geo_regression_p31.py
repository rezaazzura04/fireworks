"""P3.2a regression tests for every geographic case documented in P3.1 (docs/TERRITORIAL_CLASSIFICATION_DESIGN.md section 12 and the evaluation's findings).
SYNTHETIC REPRODUCTIONS: each fixture is invented geometry built to REPRODUCE THE STRUCTURE the P3.1 evidence describes (a point N km from a polygon, on land / on foreign land / on
no land). They prove the engine treats those structures as the design says; they do NOT show that any real file or real coordinate behaves that way (that needs real layers: NOT VERIFIED).
The tolerances are the P3.1 candidates passed as explicit test inputs (3 km etc.): they are not adopted by the engine."""
import pytest
from shapely.geometry import box

from geo import territory as T
from tests.geo_fixtures import M_PER_DEG_LAT, PARAMS, deg_for_m, make_layers

PROV_A = box(0, 0, 1, 1)                                     # a province polygon (lon 0..1, lat 0..1) near the equator
IDN_LAND = box(-0.5, -0.5, 1.5, 1.2)                         # Indonesian land that extends past the polygon (generalised coastline)
FOREIGN = ("PNG", box(2.0, -0.5, 3.5, 1.2))                  # foreign land 55 km east of the Indonesian land edge (1.5 -> 2.0)


def km_south(km):                                            # a point `km` south of the province polygon's south edge (lat 0), still on IDN land
    return -km * 1000.0 / M_PER_DEG_LAT


def classify(lat, lon, layers, params=PARAMS):
    return T.classify_point(lat, lon, layers, params)


def base():
    return make_layers({"P-A": PROV_A}, [IDN_LAND], [FOREIGN])


@pytest.mark.parametrize("name, km, expected_class", [
    ("Jayapura (2.4 km from the Papua polygon, on Indonesian land)", 2.4, T.IDN_LAND_NEAR_PROVINCE),
    ("Ambon (0.1 km from the Maluku polygon)", 0.1, T.IDN_LAND_NEAR_PROVINCE),
    ("Bengkulu (0.4 km from the Bengkulu polygon)", 0.4, T.IDN_LAND_NEAR_PROVINCE),
    ("Sumbawa coast (1.5 km outside the generalised polygon)", 1.5, T.IDN_LAND_NEAR_PROVINCE),
    ("Wangi-Wangi (3.9 km)", 3.9, T.IDN_LAND_UNASSIGNED),
    ("Waisai (3.5 km)", 3.5, T.IDN_LAND_UNASSIGNED),
    ("Dobo, Aru Islands (4.9 km)", 4.9, T.IDN_LAND_UNASSIGNED)])
def test_p31_coastal_and_small_island_cases_on_indonesian_land(name, km, expected_class):
    r = classify(km_south(km), 0.5, base())
    assert r.territory_class == expected_class, name
    assert r.province_code is None                                                      # visible, never dropped, never forced into a province
    assert r.country_code == "IDN" and r.nearest_province_code == "P-A" and r.nearest_province_distance_m == pytest.approx(km * 1000, rel=0.01, abs=3)


def test_p31_without_a_tolerance_every_one_of_those_points_stays_visible_as_indonesian_land_without_province():
    for km in (0.1, 0.4, 1.5, 2.4, 3.5, 3.9, 4.9):
        r = classify(km_south(km), 0.5, base(), T.Parameters())
        assert r.territory_class == T.IDN_LAND_UNASSIGNED and r.province_code is None


def test_p31_png_land_inside_the_bounding_box_is_foreign_and_near_the_border_ambiguous_never_indonesian():
    layers = make_layers({"P-A": PROV_A}, [IDN_LAND], [("PNG", box(1.5 + deg_for_m(2000), -0.5, 3.5, 1.2))])        # PNG land edge 2 km from the Indonesian land edge
    far = classify(0.5, 3.0, layers)
    assert (far.territory_class, far.country_code, far.province_code) == (T.FOREIGN_LAND, "PNG", None)
    near = classify(0.5, 1.5 + deg_for_m(2100), layers)             # on PNG land, about 2.1 km from Indonesian land
    assert (near.territory_class, near.ambiguity_reason, near.province_code) == (T.COASTAL_AMBIGUOUS, "border", None)
    for lon in (1.5 + deg_for_m(2100), 2.0, 3.0):
        assert classify(0.5, lon, layers, T.Parameters(t_land_m=1e6, t_coast_m=1e6, t_border_m=0.0, t_gap_m=0.0)).territory_class not in T.INDONESIAN_CLASSES


def test_p31_timor_leste_side_near_atambua_is_foreign_land():
    layers = make_layers({"P-A": PROV_A}, [IDN_LAND], [("TLS", box(1.5 + deg_for_m(8000), -0.5, 3.5, 1.2))])
    r = classify(0.5, 2.0, layers)
    assert (r.territory_class, r.country_code, r.province_code) == (T.FOREIGN_LAND, "TLS", None)


def test_p31_arafura_cluster_over_open_water_is_water_unspecified_without_any_claim():
    r = classify(-9.5 + 9.5 - 5.0, 20.0, base())                                          # far from every layer
    assert r.territory_class == T.WATER_UNSPECIFIED and r.province_code is None and r.country_code is None and r.land_flag is False
    assert r.maritime_zones is None and "maritime_zone_not_evaluated" in r.flags         # nothing about jurisdiction, nothing about whether it is a real fire


def test_p31_a_real_fire_on_an_island_that_the_land_layer_omits_is_ambiguous_not_water():
    """The land layer does not contain the island, but a province polygon (or the land layer) lies 800 m away."""
    layers = make_layers({"P-A": PROV_A, "P-ISL": box(5.0, 0.0, 5.1, 0.1)}, [IDN_LAND], [FOREIGN])         # the polygon P-ISL has no land under it in L2
    r = classify(0.05, 5.1 + deg_for_m(800), layers)
    assert (r.territory_class, r.ambiguity_reason) == (T.COASTAL_AMBIGUOUS, "shoreline")
    assert classify(0.05, 5.05, layers).territory_class == T.IN_PROVINCE                   # inside the polygon over water: kept, with the flag
    assert "polygon_over_water" in classify(0.05, 5.1 - 1e-4, layers).flags or "polygon_over_water_far" in classify(0.05, 5.1 - 1e-4, layers).flags


def test_p31_a_point_inside_a_province_polygon_where_the_land_layer_says_sea_stays_in_province_with_a_metric():
    layers = make_layers({"P-A": box(0, 0, 1, 1.01)}, [box(-0.5, -0.5, 1.5, 1.0)], [])
    r = classify(1.005, 0.5, layers)                                                       # 0.5 km from the land layer's edge
    assert r.territory_class == T.IN_PROVINCE and "polygon_over_water" in r.flags and r.evidence["distance_to_l2_land_m"] == pytest.approx(552.9, abs=2)


def test_p31_a_point_on_the_shared_edge_of_two_provinces_takes_the_lower_code_and_is_flagged():
    layers = make_layers({"P-B": box(1, 0, 2, 1), "P-A": box(0, 0, 1, 1)}, [IDN_LAND], [])
    r = classify(0.5, 1.0, layers)
    assert (r.territory_class, r.province_code, r.flags) == (T.IN_PROVINCE, "P-A", ("on_boundary",))


def test_p31_two_provinces_within_the_gap_of_a_coastal_point_are_ambiguous():
    layers = make_layers({"P-A": box(0, 0, 1, 1), "P-B": box(1.01, 0, 2, 1)}, [box(-0.5, -0.5, 2.5, 1.2)], [])
    r = classify(0.5, 1.005, layers)
    assert (r.territory_class, r.ambiguity_reason) == (T.COASTAL_AMBIGUOUS, "province_tie") and r.province_code is None


@pytest.mark.parametrize("lat, lon", [(0.0, 0.0), (float("nan"), 1.0), (1.0, float("nan"))])
def test_p31_origin_and_nan_are_unknown(lat, lon):
    assert classify(lat, lon, base()).unknown_reason == "invalid_coordinates"


def test_p31_boundary_file_missing_on_a_fresh_install_is_unknown_for_every_point_and_labels_nothing():
    for lat, lon in ((0.5, 0.5), (-0.01, 0.5), (3.0, 3.0)):
        r = T.classify_point(lat, lon, T.LayerSet() if hasattr(T, "LayerSet") else __import__("geo.layers", fromlist=["LayerSet"]).LayerSet(), PARAMS)
        assert (r.territory_class, r.unknown_reason, r.province_code) == (T.UNKNOWN, "layer_unavailable:L1", None)


def test_p31_the_conditional_rule_versus_a_flat_snap():
    """P3.1: a flat 3 km snap attached 20 PNG-land, 14 Timor-Leste-land and 85 not-on-land observations to Indonesian provinces. Reproduced structurally: points 1 km outside
    the Indonesian land edge on foreign land and on open water get no province and no Indonesian class, while the same distance on Indonesian land is recovered as evidence."""
    layers = make_layers({"P-A": PROV_A}, [IDN_LAND], [("PNG", box(1.5 + deg_for_m(1000), -0.5, 3.5, 1.2))])
    on_idn = classify(km_south(1.0), 0.5, layers)
    on_png = classify(0.5, 1.5 + deg_for_m(1500), layers)
    on_sea = classify(-0.5 - deg_for_m(900), 0.5, layers)
    assert on_idn.territory_class == T.IDN_LAND_NEAR_PROVINCE
    for r in (on_png, on_sea):
        assert r.territory_class not in T.INDONESIAN_CLASSES and r.province_code is None
    assert on_sea.territory_class == T.COASTAL_AMBIGUOUS and on_sea.ambiguity_reason == "shoreline"


def test_p31_the_maritime_jurisdiction_is_never_inferred_from_province_polygons():
    layers = make_layers({"P-OVER-SEA": box(10, 10, 11, 11)}, [IDN_LAND], [])
    r = classify(10.5, 10.5, layers)
    assert r.territory_class == T.IN_PROVINCE and r.maritime_zones is None and r.land_flag is False
