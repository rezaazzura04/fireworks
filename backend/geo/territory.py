"""Pure territorial classification engine (P3.2a). No FastAPI, no database, no network, no environment, no file access, no global state.

    classify_point(lat, lon, layers: LayerSet, params: Parameters, expected_layer_versions=None) -> Classification

Seven classes: IN_PROVINCE, IDN_LAND_NEAR_PROVINCE, IDN_LAND_UNASSIGNED, FOREIGN_LAND, WATER_UNSPECIFIED, COASTAL_AMBIGUOUS, UNKNOWN.

PRECEDENCE (first match wins; the step number is in every result; `reasons` names the evidence):
  S1  invalid coordinates (not a number, NaN/inf, |lat|>90, |lon|>180, or exactly (0, 0))                       -> UNKNOWN(invalid_coordinates)
  S2  L1 or L2 missing; a layer's version differs from `expected_layer_versions`; an expected L3/L4 missing       -> UNKNOWN(layer_unavailable:<L> | layer_version_mismatch:<L>)
  S3  the point lies on land of SEVERAL countries in L2 (overlap)                                                -> COASTAL_AMBIGUOUS(land_layer_overlap)
  S4  one or more L1 province polygons cover the point (boundary-inclusive):
        L2 says domestic land (and L4, if present, does not say water)  -> IN_PROVINCE (lowest code wins a shared edge; flag on_boundary)
        L2 says domestic land but L4 says water                         -> COASTAL_AMBIGUOUS(land_water_layer_disagreement)
        L2 says no land                                                 -> IN_PROVINCE + flag polygon_over_water | polygon_over_water_far | polygon_over_water_unclassified
        L2 says FOREIGN land                                            -> COASTAL_AMBIGUOUS(border_disagreement)
  S5  not in a province, L2 says domestic land:
        L4 says water                                                   -> COASTAL_AMBIGUOUS(land_water_layer_disagreement)
        nearest province within t_land and the 2nd nearest farther by >= t_gap -> IDN_LAND_NEAR_PROVINCE   (province_code stays None: see below)
        nearest province within t_land but a second one is closer than t_gap more -> COASTAL_AMBIGUOUS(province_tie)
        otherwise (also when t_land is unset)                            -> IDN_LAND_UNASSIGNED
  S6  not in a province, L2 says FOREIGN land (one country):
        domestic land within t_border                                    -> COASTAL_AMBIGUOUS(border)
        otherwise                                                        -> FOREIGN_LAND(country)         (never any Indonesian class, whatever the parameters)
  S7  not in a province, L2 says no land:
        t_coast unset                                                    -> COASTAL_AMBIGUOUS(shoreline_tolerance_unset)
        nearest province polygon or nearest L2 land within t_coast       -> COASTAL_AMBIGUOUS(shoreline)
        otherwise                                                        -> WATER_UNSPECIFIED   (no jurisdiction claim; L3 zone labels only when an L3 layer is supplied)

WHAT IS DELIBERATELY NOT DONE
 * No tolerance has a default value. `Parameters()` is "nothing adopted": t_land unset -> no IDN_LAND_NEAR_PROVINCE; t_coast unset -> nothing is ever called water;
   t_border unset -> exact comparison. The 3 km figure of the P3.1 design is NOT in this module.
 * `province_code` is set ONLY by polygon containment (S4). IDN_LAND_NEAR_PROVINCE reports `nearest_province_code` and the distance as EVIDENCE;
   assigning a province by tolerance is a P3.2b decision that needs approval (this is stricter than the P3.1 design sketch, on purpose).
 * Maritime jurisdiction is never inferred from L1. Absence of a province polygon is never read as water or as foreign.
 * Missing layers never fall back to another layer; they produce UNKNOWN with the reason."""
from __future__ import annotations

import hashlib
import json
import math
import numbers
from dataclasses import dataclass, field
from typing import Mapping, Optional, Sequence

import numpy as np
import shapely
from shapely.geometry import Point

from .geodesy import distance_to_geometry_m
from .layers import LayerSet

RULES_VERSION = "territory-rules-p3.2a-1"

IN_PROVINCE = "IN_PROVINCE"
IDN_LAND_NEAR_PROVINCE = "IDN_LAND_NEAR_PROVINCE"
IDN_LAND_UNASSIGNED = "IDN_LAND_UNASSIGNED"
FOREIGN_LAND = "FOREIGN_LAND"
WATER_UNSPECIFIED = "WATER_UNSPECIFIED"
COASTAL_AMBIGUOUS = "COASTAL_AMBIGUOUS"
UNKNOWN = "UNKNOWN"
CLASSES = (IN_PROVINCE, IDN_LAND_NEAR_PROVINCE, IDN_LAND_UNASSIGNED, FOREIGN_LAND, WATER_UNSPECIFIED, COASTAL_AMBIGUOUS, UNKNOWN)
INDONESIAN_CLASSES = frozenset({IN_PROVINCE, IDN_LAND_NEAR_PROVINCE, IDN_LAND_UNASSIGNED})
ABSTAIN_CLASSES = frozenset({COASTAL_AMBIGUOUS, UNKNOWN})


def _opt_m(name: str, v):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, numbers.Real) or not math.isfinite(v) or v < 0:
        raise ValueError(f"{name} must be None (unset) or a finite number >= 0 metres, got {v!r}")
    return float(v)


@dataclass(frozen=True)
class Parameters:
    """Tolerances in METRES (geodesic). None = NOT SET (no value is adopted by default; see the module docstring for what each unset value means)."""
    t_land_m: Optional[float] = None       # IDN land outside every province polygon: nearest-province evidence window
    t_coast_m: Optional[float] = None      # shoreline ambiguity window (and the polygon_over_water threshold)
    t_border_m: Optional[float] = None     # foreign land close to domestic land -> ambiguous
    t_gap_m: Optional[float] = None        # second-nearest province must be at least this much farther

    def __post_init__(self):
        for n in ("t_land_m", "t_coast_m", "t_border_m", "t_gap_m"):
            object.__setattr__(self, n, _opt_m(n, getattr(self, n)))
        if self.t_land_m is not None and self.t_gap_m is None:
            raise ValueError("t_gap_m must be set whenever t_land_m is set (a tie rule is part of the same decision)")

    def as_dict(self) -> dict:
        return {"t_land_m": self.t_land_m, "t_coast_m": self.t_coast_m, "t_border_m": self.t_border_m, "t_gap_m": self.t_gap_m}

    def fingerprint(self) -> str:
        return "pf-" + hashlib.sha256(json.dumps(self.as_dict(), sort_keys=True).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Classification:
    territory_class: str
    precedence_step: int
    reasons: tuple
    lat: object
    lon: object
    province_code: Optional[str] = None               # polygon containment only (S4)
    attribution_method: str = "none"                   # 'polygon' | 'none'
    nearest_province_code: Optional[str] = None
    nearest_province_distance_m: Optional[float] = None
    second_province_code: Optional[str] = None
    second_province_distance_m: Optional[float] = None
    country_code: Optional[str] = None
    land_flag: Optional[bool] = None                   # None = not determined
    ambiguity_reason: Optional[str] = None
    unknown_reason: Optional[str] = None
    flags: tuple = ()
    maritime_zones: Optional[tuple] = None             # None = L3 not evaluated; () = evaluated, no zone covers the point
    evidence: dict = field(default_factory=dict)
    rules_version: str = RULES_VERSION
    layer_set_version: Optional[str] = None
    layers: tuple = ()
    parameters: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in ("territory_class", "precedence_step", "lat", "lon", "province_code", "attribution_method", "nearest_province_code",
                                           "nearest_province_distance_m", "second_province_code", "second_province_distance_m", "country_code", "land_flag",
                                           "ambiguity_reason", "unknown_reason", "rules_version", "layer_set_version", "parameters", "evidence")}
        d["reasons"], d["flags"] = list(self.reasons), list(self.flags)
        d["maritime_zones"] = None if self.maritime_zones is None else list(self.maritime_zones)
        d["layers"] = list(self.layers)
        for k in ("lat", "lon"):
            if not isinstance(d[k], (int, float)) or isinstance(d[k], bool) or not math.isfinite(d[k]):
                d[k] = repr(d[k])
        return d


def _m(x):
    return None if x is None or x == math.inf else round(float(x), 3)


def _coordinates_problem(lat, lon) -> Optional[str]:
    for n, v in (("lat", lat), ("lon", lon)):
        if isinstance(v, bool) or not isinstance(v, numbers.Real):
            return f"{n} is not a number ({type(v).__name__})"
        if not math.isfinite(v):
            return f"{n} is not finite"
    if abs(lat) > 90:
        return "|lat| > 90"
    if abs(lon) > 180:
        return "|lon| > 180"
    if lat == 0 and lon == 0:
        return "(0, 0) is the null-island placeholder, not an observation"
    return None


def _ranked(geoms: Sequence, lat: float, lon: float, keep_second: bool) -> list:
    """[(index, exact_m)] sorted by exact distance. Ranking by cheap planar degrees, exact ellipsoidal distance for the plausible nearest few (docs in geodesy.py)."""
    if not len(geoms):
        return []
    pl = shapely.distance(np.asarray(geoms, dtype=object), Point(lon, lat))
    order = np.argsort(pl, kind="stable")
    n_min = min(2 if keep_second else 1, len(geoms))
    chosen = [int(i) for i in order[:n_min]]
    ref = float(pl[order[n_min - 1]])
    for i in order[n_min:]:
        if float(pl[i]) <= ref * 1.05 + 1e-12:
            chosen.append(int(i))
        else:
            break
    return sorted(((i, distance_to_geometry_m(lat, lon, geoms[i])) for i in chosen), key=lambda t: (t[1], t[0]))


def classify_point(lat, lon, layers: LayerSet, params: Parameters, *, expected_layer_versions: Optional[Mapping[str, str]] = None) -> Classification:
    ls_version = None
    layer_info: tuple = ()
    base = dict(lat=lat, lon=lon, parameters=params.as_dict())

    def out(cls: str, step: int, reasons, **kw) -> Classification:
        return Classification(territory_class=cls, precedence_step=step, reasons=tuple(reasons), layer_set_version=ls_version, layers=layer_info, rules_version=RULES_VERSION, **base, **kw)

    # S1
    problem = _coordinates_problem(lat, lon)
    if problem:
        return out(UNKNOWN, 1, ["S1:invalid_coordinates"], unknown_reason="invalid_coordinates", evidence={"detail": problem})
    lat, lon = float(lat), float(lon)
    base["lat"], base["lon"] = lat, lon
    ls_version = layers.version_with(params.fingerprint())
    layer_info = tuple((d["role"], d["version"] if d["present"] else None, d["label"] if d["present"] else None,
                        d["provenance"]["licence_status"] if d["present"] else None) for d in layers.provenance())
    # S2
    missing = [r for r, lay in (("L1", layers.l1), ("L2", layers.l2)) if lay is None]
    if expected_layer_versions:
        have = layers.versions()
        missing += [r for r, v in expected_layer_versions.items() if r in have and v is not None and have[r] is None and r not in missing]
    if missing:
        r = sorted(missing)[0]
        return out(UNKNOWN, 2, [f"S2:layer_unavailable:{r}"], unknown_reason=f"layer_unavailable:{r}", evidence={"missing_layers": sorted(missing)})
    if expected_layer_versions:
        have = layers.versions()
        bad = sorted(r for r, v in expected_layer_versions.items() if r in have and have[r] != v)
        if bad:
            return out(UNKNOWN, 2, [f"S2:layer_version_mismatch:{bad[0]}"], unknown_reason=f"layer_version_mismatch:{bad[0]}",
                       evidence={"mismatched_layers": {r: {"expected": expected_layer_versions[r], "actual": have[r]} for r in bad}})

    l1, l2, l3, l4 = layers.l1, layers.l2, layers.l3, layers.l4
    pt = Point(lon, lat)
    domestic = l2.domestic_country_code
    prov_codes = sorted(f.code for f, g in zip(l1.features, l1.geoms) if g.covers(pt))
    countries = sorted({f.country_code for f, g in zip(l2.features, l2.geoms) if g.covers(pt)})
    water_mask = bool(l4 is not None and any(g.covers(pt) for g in l4.geoms))
    ev: dict = {"covering_provinces": prov_codes, "countries_covering": countries, "water_mask_covers": water_mask if l4 is not None else None}

    # S3
    if len(countries) > 1:
        return out(COASTAL_AMBIGUOUS, 3, ["S3:land_layer_overlap"], ambiguity_reason="land_layer_overlap", land_flag=True, evidence=ev)
    country = countries[0] if countries else None
    on_land = country is not None

    # S4
    if prov_codes:
        flags = ["on_boundary"] if len(prov_codes) > 1 else []
        common = dict(province_code=prov_codes[0], attribution_method="polygon", country_code=country, land_flag=on_land)
        if country == domestic:
            if water_mask:
                return out(COASTAL_AMBIGUOUS, 4, ["S4:L1_contains", "S4:L2_domestic_land", "S4:L4_says_water"], ambiguity_reason="land_water_layer_disagreement",
                           province_code=None, attribution_method="none", country_code=country, land_flag=on_land, flags=tuple(flags), evidence=ev)
            return out(IN_PROVINCE, 4, ["S4:L1_contains", "S4:L2_domestic_land"], flags=tuple(flags), evidence=ev, **common)
        if country is None:
            d_land = min((d for _, d in _ranked(l2.geoms, lat, lon, False)), default=math.inf)
            ev["distance_to_l2_land_m"] = _m(d_land)
            if params.t_coast_m is None:
                flags.append("polygon_over_water_unclassified")
            else:
                flags.append("polygon_over_water" if d_land <= params.t_coast_m else "polygon_over_water_far")
            return out(IN_PROVINCE, 4, ["S4:L1_contains", "S4:L2_no_land"], flags=tuple(flags), evidence=ev, **common)
        return out(COASTAL_AMBIGUOUS, 4, ["S4:L1_contains", "S4:L2_foreign_land"], ambiguity_reason="border_disagreement", country_code=country, land_flag=True,
                   flags=tuple(flags), evidence=ev)

    # not in any province polygon from here on: province_code stays None
    near = _ranked(l1.geoms, lat, lon, True)
    n1 = (l1.features[near[0][0]].code, near[0][1]) if near else (None, math.inf)
    n2 = (l1.features[near[1][0]].code, near[1][1]) if len(near) > 1 else (None, math.inf)
    nearest = dict(nearest_province_code=n1[0], nearest_province_distance_m=_m(n1[1]), second_province_code=n2[0], second_province_distance_m=_m(n2[1]))

    # S5
    if country == domestic:
        if water_mask:
            return out(COASTAL_AMBIGUOUS, 5, ["S5:L1_miss", "S5:L2_domestic_land", "S5:L4_says_water"], ambiguity_reason="land_water_layer_disagreement",
                       country_code=country, land_flag=True, evidence=ev, **nearest)
        flags = []
        if params.t_land_m is None:
            flags.append("tolerance_unset:t_land_m")
        elif n1[1] <= params.t_land_m:
            if n2[1] - n1[1] >= params.t_gap_m:
                return out(IDN_LAND_NEAR_PROVINCE, 5, ["S5:L1_miss", "S5:L2_domestic_land", "S5:nearest_within_t_land", "S5:second_beyond_t_gap"],
                           country_code=country, land_flag=True, flags=("province_not_assigned_by_tolerance",), evidence=ev, **nearest)
            return out(COASTAL_AMBIGUOUS, 5, ["S5:L1_miss", "S5:L2_domestic_land", "S5:province_tie"], ambiguity_reason="province_tie", country_code=country,
                       land_flag=True, evidence=ev, **nearest)
        return out(IDN_LAND_UNASSIGNED, 5, ["S5:L1_miss", "S5:L2_domestic_land", "S5:no_province_within_t_land"], country_code=country, land_flag=True,
                   flags=tuple(flags), evidence=ev, **nearest)

    # S6
    if on_land:
        d_dom = min((d for i, d in _ranked([g for f, g in zip(l2.features, l2.geoms) if f.country_code == domestic], lat, lon, False)), default=math.inf)
        ev["distance_to_domestic_land_m"] = _m(d_dom)
        if params.t_border_m is not None and d_dom <= params.t_border_m:
            return out(COASTAL_AMBIGUOUS, 6, ["S6:L1_miss", "S6:L2_foreign_land", "S6:domestic_land_within_t_border"], ambiguity_reason="border", country_code=country,
                       land_flag=True, evidence=ev, **nearest)
        flags = ("tolerance_unset:t_border_m",) if params.t_border_m is None else ()
        return out(FOREIGN_LAND, 6, ["S6:L1_miss", "S6:L2_foreign_land"], country_code=country, land_flag=True, flags=flags, evidence=ev, **nearest)

    # S7
    d_land = min((d for _, d in _ranked(l2.geoms, lat, lon, False)), default=math.inf)
    ev["distance_to_l2_land_m"] = _m(d_land)
    if params.t_coast_m is None:
        return out(COASTAL_AMBIGUOUS, 7, ["S7:L1_miss", "S7:L2_no_land", "S7:t_coast_unset"], ambiguity_reason="shoreline_tolerance_unset", land_flag=False, evidence=ev, **nearest)
    if min(d_land, n1[1]) <= params.t_coast_m:
        return out(COASTAL_AMBIGUOUS, 7, ["S7:L1_miss", "S7:L2_no_land", "S7:within_t_coast_of_a_layer"], ambiguity_reason="shoreline", land_flag=False, evidence=ev, **nearest)
    zones: Optional[tuple] = None
    flags = []
    if l3 is None:
        flags.append("maritime_zone_not_evaluated")
    else:
        zones = tuple(sorted({z for z, g in zip((z for z, _ in l3.zones), l3.geoms) if g.covers(pt)}))
    ev["water_mask_confirms"] = True if water_mask else None
    return out(WATER_UNSPECIFIED, 7, ["S7:L1_miss", "S7:L2_no_land", "S7:beyond_t_coast_of_both_layers"], land_flag=False, flags=tuple(flags), maritime_zones=zones, evidence=ev, **nearest)


def classify_batch(points: Sequence[tuple], layers: LayerSet, params: Parameters, *, expected_layer_versions: Optional[Mapping[str, str]] = None) -> list:
    return [classify_point(lat, lon, layers, params, expected_layer_versions=expected_layer_versions) for lat, lon in points]
