"""P3.2a geodesic distances. SYNTHETIC geometry; the reference values are published constants, not data."""
import math
import random

import pytest
from shapely.geometry import MultiPolygon, Point, box

from geo.geodesy import GeodesyError, distance_to_geometry_m, vincenty_inverse_m


def test_vincenty_reproduces_the_published_flinders_peak_buninyong_distance():
    lat1, lon1 = -(37 + 57 / 60 + 3.72030 / 3600), 144 + 25 / 60 + 29.52440 / 3600
    lat2, lon2 = -(37 + 39 / 60 + 10.15610 / 3600), 143 + 55 / 60 + 35.38390 / 3600
    assert vincenty_inverse_m(lat1, lon1, lat2, lon2) == pytest.approx(54972.271, abs=0.01)


def test_one_degree_at_the_equator_matches_the_wgs84_values_and_a_degree_of_longitude_shrinks_with_latitude():
    assert vincenty_inverse_m(0, 110, 0, 111) == pytest.approx(111319.49, abs=0.1)
    assert vincenty_inverse_m(0, 110, 1, 110) == pytest.approx(110574.39, abs=0.1)
    assert vincenty_inverse_m(-8, 110, -8, 111) == pytest.approx(111319.49 * math.cos(math.radians(-8)), rel=0.01)


def test_distance_is_symmetric_zero_for_identical_points_and_finite_for_random_points():
    rng = random.Random(7)
    for _ in range(100):
        a, b = (rng.uniform(-11, 6), rng.uniform(95, 141)), (rng.uniform(-11, 6), rng.uniform(95, 141))
        d1, d2 = vincenty_inverse_m(*a, *b), vincenty_inverse_m(*b, *a)
        assert d1 == pytest.approx(d2, abs=1e-6) and 0 <= d1 < 6.0e6
    assert vincenty_inverse_m(3.0, 100.0, 3.0, 100.0) == 0.0


def test_non_convergence_raises_instead_of_returning_a_number():
    with pytest.raises(GeodesyError):
        vincenty_inverse_m(0.0, 0.0, 10.0, 90.0, max_iter=1, tol=1e-30)


@pytest.mark.parametrize("lat0", [-8.0, 0.0, 5.0])
def test_distance_to_a_polygon_equals_a_brute_force_search_along_its_edges(lat0):
    poly = box(110.0, lat0, 110.5, lat0 + 0.4)
    rng = random.Random(11)
    ring = poly.exterior
    samples = [ring.interpolate(i / 4000, normalized=True) for i in range(4001)]
    for _ in range(25):
        lat, lon = lat0 + rng.uniform(-0.6, 1.0), 110 + rng.uniform(-0.7, 1.2)
        if poly.covers(Point(lon, lat)):
            assert distance_to_geometry_m(lat, lon, poly) == 0.0
            continue
        brute = min(vincenty_inverse_m(lat, lon, s.y, s.x) for s in samples)
        got = distance_to_geometry_m(lat, lon, poly)
        # `brute` is a minimum over a SAMPLE of the edge (spacing about 50 m), so it can only over-estimate the true minimum by up to half a spacing:
        assert got >= brute - 60.0                              # the reported distance is a distance to a real point, never meaningfully below the minimum
        assert got == pytest.approx(brute, rel=0.02, abs=60.0)  # and within the documented few-percent / sampling tolerance


def test_the_distance_of_a_point_to_the_land_strip_used_by_the_fixtures_is_what_the_arithmetic_says():
    assert distance_to_geometry_m(-0.01, 110.5, box(110, 0, 111, 1)) == pytest.approx(1105.74, abs=1.0)
    assert distance_to_geometry_m(1.005, 110.5, box(110, 0, 111, 1)) == pytest.approx(552.87, abs=1.0)


def test_multipolygon_and_empty_geometries():
    mp = MultiPolygon([box(0.1, 0.1, 0.2, 0.2), box(5, 5, 5.1, 5.1)])
    assert distance_to_geometry_m(5.0, 5.2, mp) == pytest.approx(vincenty_inverse_m(5.0, 5.2, 5.0, 5.1), rel=0.01)
    assert distance_to_geometry_m(1.0, 1.0, box(0, 0, 0, 0).buffer(0)) == math.inf


def test_geometry_is_not_modified():
    g = box(110, 0, 111, 1)
    before = g.wkb
    distance_to_geometry_m(2.0, 112.0, g)
    assert g.wkb == before
