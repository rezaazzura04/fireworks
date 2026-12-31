"""SYNTHETIC reference layers and benchmark cases. The geography is INVENTED (boxes near lon 110-114, lat -0.1..4), it is not Indonesia and says nothing about it.
It exists so that every class, every precedence step and the benchmark machinery can be tested without any real dataset. Codes are 'SYN-*' (never official codes).

Map (lon x lat), L1 = province polygons, L2 = land:
  L1  SYN-A 110..111 x 0..1      SYN-B 111..112 x 0..1.01 (1 km past the land edge)   SYN-D 112.01..112.05 x 0.5..0.6 (overlaps foreign land)
      SYN-E 111..111.1 x 1.5..1.6 (over open water)   SYN-F 109.9..110 x 2..2.02   SYN-G 110.01..110.1 x 2..2.02 (F and G leave a 1.1 km gap)
  L2  IDN mainland 109.98..112 x -0.02..1.0 | IDN islet 113..113.2 x 0.4..0.6 (no province polygon) | IDN island 110.40..110.46 x -0.0541..-0.0441 (4.9 km from SYN-A)
      IDN tie land 109.9..110.1 x 2..2.02 | foreign ZZF 112.02..113 x -0.02..1.0 (2.2 km from the IDN mainland)
  L3  one zone SYN_ZONE_1 110..113 x 2.5..4      L4  water polygons: a lake 110.6..110.7 x 0.2..0.3 and a pond 110.2..110.3 x -0.015..-0.005"""
from __future__ import annotations

from shapely.geometry import box

from .benchmark_cases import BenchmarkCase, SYN_CASES_SPEC
from .layers import LandFeature, LandLayer, LayerProvenance, LayerSet, MaritimeLayer, ProvinceFeature, ProvinceLayer, WaterMaskLayer

TEST_ONLY_PARAMETERS = {"t_land_m": 3000.0, "t_coast_m": 1000.0, "t_border_m": 3000.0, "t_gap_m": 500.0}   # TEST VALUES, NOT ADOPTED, NOT A RECOMMENDATION

PROVENANCE = LayerProvenance(source="SYNTHETIC test geometry (invented; not Indonesia)", crs="EPSG:4326", datum="NONE (synthetic)", licence_status="NOT_APPLICABLE_SYNTHETIC",
                             origin="SYNTHETIC", redistribution="ALLOWED", note="created in P3.2a for tests")


def _l1(label="syn-l1"):
    return ProvinceLayer([ProvinceFeature("SYN-A", "Synthetic A", box(110, 0, 111, 1)), ProvinceFeature("SYN-B", "Synthetic B", box(111, 0, 112, 1.01)),
                          ProvinceFeature("SYN-D", "Synthetic D", box(112.01, 0.5, 112.05, 0.6)), ProvinceFeature("SYN-E", "Synthetic E", box(111, 1.5, 111.1, 1.6)),
                          ProvinceFeature("SYN-F", "Synthetic F", box(109.9, 2, 110, 2.02)), ProvinceFeature("SYN-G", "Synthetic G", box(110.01, 2, 110.1, 2.02))],
                         label=label, provenance=PROVENANCE)


def _l2(label="syn-l2"):
    return LandLayer([LandFeature("IDN", box(109.98, -0.02, 112, 1.0)), LandFeature("IDN", box(113, 0.4, 113.2, 0.6)), LandFeature("IDN", box(110.40, -0.0541, 110.46, -0.0441)),
                      LandFeature("IDN", box(109.9, 2, 110.1, 2.02)), LandFeature("ZZF", box(112.02, -0.02, 113, 1.0))], label=label, provenance=PROVENANCE)


def _l3(label="syn-l3"):
    return MaritimeLayer([("SYN_ZONE_1", box(110, 2.5, 113, 4))], label=label, provenance=PROVENANCE)


def _l4(label="syn-l4"):
    return WaterMaskLayer([box(110.6, 0.2, 110.7, 0.3), box(110.2, -0.015, 110.3, -0.005)], label=label, provenance=PROVENANCE)


def layers(*, l3: bool = False, l4: bool = False, l1: bool = True, l2: bool = True) -> LayerSet:
    return LayerSet(l1=_l1() if l1 else None, l2=_l2() if l2 else None, l3=_l3() if l3 else None, l4=_l4() if l4 else None)


def cases() -> list:
    return [BenchmarkCase(case_id=c[0], name=c[1], category=c[2], lat=c[3], lon=c[4], coordinate_status="SYNTHETIC" if c[5] != "INVALID" else "INVALID_BY_DESIGN",
                          split=c[6], realm="SYNTHETIC", expected_kind=c[5], expected_province_code=c[7], expected_country=c[8], ground_truth="SYNTHETIC_BY_CONSTRUCTION",
                          possible_miss_causes=c[9], notes=c[10]) for c in SYN_CASES_SPEC]
