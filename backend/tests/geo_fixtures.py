"""SYNTHETIC helpers for the geo tests (P3.2a). Everything here is invented geometry; no real boundary data, no database, no .env."""
from shapely.geometry import box

from geo import synthetic
from geo.layers import LandFeature, LandLayer, LayerProvenance, LayerSet, ProvinceFeature, ProvinceLayer
from geo.territory import Parameters

PROV = synthetic.PROVENANCE
# TEST-ONLY tolerances (the P3.1 design's candidate figures, used here as inputs; they are NOT adopted anywhere and have no default in the engine)
P31_CANDIDATE = dict(t_land_m=3000.0, t_coast_m=1000.0, t_border_m=3000.0, t_gap_m=500.0)
PARAMS = Parameters(**P31_CANDIDATE)
M_PER_DEG_LAT = 110574.0          # at the equator (WGS84); tests use tolerances wide enough that the exact figure does not matter


def deg_for_m(m: float) -> float:
    return m / M_PER_DEG_LAT


def make_layers(provinces, idn_land, foreign_land=(), *, label="t", extra_countries=None) -> LayerSet:
    """provinces: {code: shapely geom}; idn_land: [geom]; foreign_land: [(country, geom)]."""
    l1 = ProvinceLayer([ProvinceFeature(c, c, g) for c, g in provinces.items()], label=label + "-l1", provenance=PROV)
    feats = [LandFeature("IDN", g) for g in idn_land] + [LandFeature(c, g) for c, g in foreign_land]
    return LayerSet(l1=l1, l2=LandLayer(feats, label=label + "-l2", provenance=PROV))


def syn(**kw) -> LayerSet:
    return synthetic.layers(**kw)
