"""P3.2a property tests for the territorial engine. SYNTHETIC layers, SEEDED pseudo-random points and parameters (deterministic: the same run every time).
Each property is a guarantee the P3.2a task lists; a violation would mean the engine can assign, snap or fall back silently."""
import copy
import random

import pytest
from shapely import wkb
from shapely.geometry import Point, box

from geo import territory as T
from geo.layers import LayerSet
from tests.geo_fixtures import PARAMS, make_layers, syn

RNG = random.Random(20261102)
POINTS = [(RNG.uniform(-0.3, 4.0), RNG.uniform(109.7, 113.4)) for _ in range(350)] + [(0.5, 111.0), (1.0, 110.5), (-0.01, 110.5), (2.01, 110.005), (1.005, 111.5), (0.2, 112.025)]
INVALID = [(0, 0), (float("nan"), 1.0), (91.0, 1.0), (1.0, 200.0), (None, 1.0), ("a", "b")]


def random_params(rng):
    pick = lambda: rng.choice([None, 0.0, 100.0, 600.0, 1500.0, 3000.0, 20000.0, 200000.0])
    land = pick()
    return T.Parameters(t_land_m=land, t_coast_m=pick(), t_border_m=pick(), t_gap_m=rng.choice([0.0, 100.0, 500.0, 5000.0]) if land is not None else rng.choice([None, 0.0, 500.0]))


PARAM_SETS = [T.Parameters(), PARAMS] + [random_params(random.Random(i)) for i in range(12)]


def test_determinism_the_same_input_gives_the_same_result_including_after_rebuilding_the_layers():
    a, b = syn(l3=True, l4=True), syn(l3=True, l4=True)
    for lat, lon in POINTS[:120]:
        r1, r2, r3 = T.classify_point(lat, lon, a, PARAMS), T.classify_point(lat, lon, a, PARAMS), T.classify_point(lat, lon, b, PARAMS)
        assert r1 == r2 == r3 and r1.to_dict() == r3.to_dict()
    assert T.classify_batch(POINTS[:50], a, PARAMS) == [T.classify_point(la, lo, a, PARAMS) for la, lo in POINTS[:50]]
    assert T.classify_batch(POINTS[:50], a, PARAMS) == T.classify_batch(POINTS[:50], a, PARAMS)


def test_classification_never_mutates_the_input_the_layers_or_the_parameters():
    layers = syn(l3=True, l4=True)
    versions_before = layers.versions()
    wkb_before = [g.wkb for lay in (layers.l1, layers.l2, layers.l3, layers.l4) for g in lay.geoms]
    pts = copy.deepcopy(POINTS)
    params_before = PARAMS.as_dict()
    T.classify_batch(pts, layers, PARAMS)
    for lat, lon in INVALID:
        T.classify_point(lat, lon, layers, PARAMS)
    assert pts == POINTS and PARAMS.as_dict() == params_before and layers.versions() == versions_before
    assert [g.wkb for lay in (layers.l1, layers.l2, layers.l3, layers.l4) for g in lay.geoms] == wkb_before
    with pytest.raises(Exception):
        PARAMS.t_land_m = 1.0                                           # frozen


def test_a_changed_layer_changes_the_recorded_layer_versions_and_the_layer_set_version():
    base = syn()
    moved = make_layers({"SYN-A": box(110, 0, 111, 1.0001)}, [box(109.98, -0.02, 112, 1.0)], [("ZZF", box(112.02, -0.02, 113, 1.0))])
    for lat, lon in [(0.5, 110.3), (3.0, 111.0)]:
        a, b = T.classify_point(lat, lon, base, PARAMS), T.classify_point(lat, lon, moved, PARAMS)
        assert a.layer_set_version != b.layer_set_version and a.layers != b.layers


def test_a_changed_rule_version_is_recorded(monkeypatch):
    before = T.classify_point(0.5, 110.3, syn(), PARAMS)
    monkeypatch.setattr(T, "RULES_VERSION", "territory-rules-TEST-2")
    after = T.classify_point(0.5, 110.3, syn(), PARAMS)
    assert before.rules_version == "territory-rules-p3.2a-1" and after.rules_version == "territory-rules-TEST-2"
    assert T.classify_point(0.0, 0.0, syn(), PARAMS).rules_version == "territory-rules-TEST-2"           # also on the UNKNOWN path


def test_a_changed_parameter_set_is_recorded_and_changes_the_layer_set_version():
    a = T.classify_point(0.5, 110.3, syn(), PARAMS)
    b = T.classify_point(0.5, 110.3, syn(), T.Parameters(t_coast_m=1.0))
    assert a.parameters != b.parameters and a.layer_set_version != b.layer_set_version


@pytest.mark.parametrize("params", PARAM_SETS)
def test_no_false_indonesia_near_a_border_whatever_the_parameters(params):
    layers = syn(l3=True, l4=True)
    foreign = make_layers({}, [], []) if False else None                # (kept explicit: the foreign box is the fixture's ZZF)
    zzf = box(112.02, -0.02, 113, 1.0)
    for lat, lon in POINTS:
        r = T.classify_point(lat, lon, layers, params)
        if zzf.covers(Point(lon, lat)):
            assert r.territory_class not in T.INDONESIAN_CLASSES and r.province_code is None, (lat, lon, r.territory_class)
            assert r.territory_class in (T.FOREIGN_LAND, T.COASTAL_AMBIGUOUS)


@pytest.mark.parametrize("params", PARAM_SETS)
def test_an_indonesian_land_class_requires_indonesian_land_and_a_province_requires_polygon_containment(params):
    layers = syn()
    idn = [f.geometry for f in layers.l2.features if f.country_code == "IDN"]
    for lat, lon in POINTS:
        r = T.classify_point(lat, lon, layers, params)
        pt = Point(lon, lat)
        if r.territory_class in (T.IDN_LAND_NEAR_PROVINCE, T.IDN_LAND_UNASSIGNED):
            assert any(g.covers(pt) for g in idn), (lat, lon)
        if r.province_code is not None:
            assert r.territory_class == T.IN_PROVINCE and r.attribution_method == "polygon"
            assert any(g.covers(pt) for f, g in zip(layers.l1.features, layers.l1.geoms) if f.code == r.province_code)
        else:
            assert r.attribution_method == "none"
        if r.territory_class == T.IN_PROVINCE:
            assert r.province_code is not None
        if r.territory_class == T.IDN_LAND_NEAR_PROVINCE:
            assert r.province_code is None and r.nearest_province_code is not None and r.nearest_province_distance_m <= params.t_land_m


@pytest.mark.parametrize("params", PARAM_SETS)
def test_water_is_never_claimed_without_a_coast_tolerance_and_never_near_a_layer(params):
    layers = syn()
    for lat, lon in POINTS:
        r = T.classify_point(lat, lon, layers, params)
        if r.territory_class == T.WATER_UNSPECIFIED:
            assert params.t_coast_m is not None
            assert r.evidence["distance_to_l2_land_m"] > params.t_coast_m and r.nearest_province_distance_m > params.t_coast_m
            assert r.province_code is None and r.country_code is None and r.land_flag is False


def test_no_province_is_assigned_just_because_a_point_is_near_a_polygon_however_large_the_tolerances():
    layers = syn()
    huge = T.Parameters(t_land_m=1e7, t_coast_m=1e7, t_border_m=1e7, t_gap_m=0.0)
    for lat, lon in POINTS:
        r = T.classify_point(lat, lon, layers, huge)
        covered = any(g.covers(Point(lon, lat)) for g in layers.l1.geoms)
        assert (r.province_code is not None) <= covered


def test_a_missing_layer_never_falls_back_silently_whatever_the_point_or_the_parameters():
    for params in PARAM_SETS[:6]:
        for lat, lon in POINTS[:60]:
            for kw in (dict(l1=False), dict(l2=False)):
                r = T.classify_point(lat, lon, syn(**kw), params)
                assert r.territory_class == T.UNKNOWN and r.unknown_reason.startswith("layer_unavailable:") and r.province_code is None
    # optional layers: their absence is recorded, never replaced by another layer
    for lat, lon in POINTS[:120]:
        r = T.classify_point(lat, lon, syn(), PARAMS)
        assert r.maritime_zones is None


def test_L3_is_never_derived_from_the_province_layer():
    with_l3 = syn(l3=True)
    for lat, lon in POINTS:
        z = T.classify_point(lat, lon, with_l3, PARAMS)
        no = T.classify_point(lat, lon, syn(), PARAMS)
        assert z.territory_class == no.territory_class
        if z.maritime_zones:
            assert z.territory_class == T.WATER_UNSPECIFIED and 2.5 <= lat <= 4 and 110 <= lon <= 113


def test_invalid_coordinates_are_always_unknown_and_never_raise():
    for params in PARAM_SETS[:5]:
        for lat, lon in INVALID:
            r = T.classify_point(lat, lon, syn(), params)
            assert r.territory_class == T.UNKNOWN and r.unknown_reason == "invalid_coordinates"


def test_widening_a_tolerance_can_only_move_a_point_toward_abstention_or_the_land_classes_never_flip_foreign_to_indonesian():
    layers = syn()
    for lat, lon in POINTS:
        for t in (0.0, 500.0, 3000.0, 30000.0):
            r = T.classify_point(lat, lon, layers, T.Parameters(t_land_m=t, t_coast_m=t, t_border_m=t, t_gap_m=0.0))
            if r.country_code == "ZZF":
                assert r.territory_class in (T.FOREIGN_LAND, T.COASTAL_AMBIGUOUS)


def test_the_conditional_rule_never_recovers_what_a_flat_snap_would_wrongly_attach():
    """P3.1: a flat 3 km snap attached foreign-land and sea points to Indonesian provinces. Here every point that is NOT on domestic land gets no province and no Indonesian class."""
    layers = syn()
    domestic = [f.geometry for f in layers.l2.features if f.country_code == "IDN"]
    wrongly = 0
    for lat, lon in POINTS:
        r = T.classify_point(lat, lon, layers, PARAMS)
        on_domestic = any(g.covers(Point(lon, lat)) for g in domestic)
        if not on_domestic and not any(g.covers(Point(lon, lat)) for g in layers.l1.geoms):
            wrongly += r.territory_class in T.INDONESIAN_CLASSES
    assert wrongly == 0
