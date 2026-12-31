"""The four reference layers of the territorial classification, as FOUR DISTINCT TYPES that cannot stand in for one another:
   L1 ProvinceLayer     administrative province polygons          ("which province polygon contains this point?")
   L2 LandLayer         land / national-territory polygons         ("is this point on land, and on whose land?")
   L3 MaritimeLayer     maritime-jurisdiction polygons             ("which legally defined maritime zone?")  -- never derived from L1
   L4 WaterMaskLayer    water-body / coastline mask                ("is this point water at a finer scale than L2?")
Nothing here fetches or bundles data: a layer is built from geometries the CALLER supplies (tests: SYNTHETIC; real use: a file the user obtained).
Every layer carries mandatory provenance (licence status may be 'UNKNOWN' but must be stated) and a content-derived version.
Codes of L1 features come from `province_codes` (name -> code), NEVER from a code column in the file."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Optional, Sequence

import shapely
from shapely.geometry import shape

from . import province_codes


class LayerBuildError(ValueError):
    """A layer cannot be built from the input. The message lists every problem found, not only the first."""


@dataclass(frozen=True)
class LayerProvenance:
    source: str                              # who produced the data (free text; 'SYNTHETIC test geometry' for fixtures)
    crs: str                                 # must be 'EPSG:4326' (geographic lon/lat); conversion happens OUTSIDE the engine
    datum: str                               # e.g. 'WGS84 (ASSUMED)'; recorded, never silently assumed
    licence_status: str                      # 'UNKNOWN' is a legal value, an omitted value is not
    origin: str = "UNKNOWN"                  # 'SYNTHETIC' | 'REAL' | 'UNKNOWN'
    edition: Optional[str] = None
    retrieved_at: Optional[str] = None
    source_sha256: Optional[str] = None
    redistribution: str = "UNKNOWN"          # 'ALLOWED' | 'NOT_ALLOWED' | 'UNKNOWN'
    approved_by: Optional[str] = None
    note: str = ""

    def __post_init__(self):
        if self.crs != "EPSG:4326":
            raise LayerBuildError(f"layer CRS must be EPSG:4326 (convert outside the engine); got {self.crs!r}")
        for f in ("source", "datum", "licence_status"):
            if not getattr(self, f):
                raise LayerBuildError(f"provenance field {f!r} is required (use 'UNKNOWN' when it is not known)")

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("source", "crs", "datum", "licence_status", "origin", "edition", "retrieved_at", "source_sha256", "redistribution", "approved_by", "note")}


def _check_geom(g, where: str, problems: list):
    if g is None or g.is_empty:
        problems.append(f"{where}: empty geometry")
        return
    if g.geom_type not in ("Polygon", "MultiPolygon"):
        problems.append(f"{where}: geometry type {g.geom_type} (Polygon/MultiPolygon required)")
        return
    if not g.is_valid:
        problems.append(f"{where}: invalid geometry ({shapely.is_valid_reason(g)}); repair it OUTSIDE the engine (scripts/validate_geometry.py) and rebuild")
    minx, miny, maxx, maxy = g.bounds
    if not (-180.0 <= minx and maxx <= 180.0 and -90.0 <= miny and maxy <= 90.0):
        problems.append(f"{where}: coordinates outside lon/lat range {g.bounds}")
    elif maxx - minx > 180.0:
        problems.append(f"{where}: longitude span > 180 degrees (antimeridian crossing is not supported)")


def _content_hash(items) -> str:
    h = hashlib.sha256()
    for key, geom in items:
        h.update(str(key).encode("utf-8") + b"\x00")
        h.update(shapely.to_wkb(geom, hex=False, output_dimension=2, byte_order=1))
    return h.hexdigest()


def _prepared(geoms):
    for g in geoms:
        shapely.prepare(g)
    return tuple(geoms)


@dataclass(frozen=True)
class ProvinceFeature:
    code: str
    name: str
    geometry: object


@dataclass(frozen=True)
class LandFeature:
    country_code: str
    geometry: object


class _Layer:
    role = "?"

    @property
    def version(self) -> str:
        return f"{self.role}:{self.label}:{self.content_sha256[:12]}"

    def describe(self) -> dict:
        return {"role": self.role, "label": self.label, "version": self.version, "content_sha256": self.content_sha256, "features": self.feature_count,
                "provenance": self.provenance.to_dict()}


class ProvinceLayer(_Layer):
    role = "L1"

    def __init__(self, features: Sequence[ProvinceFeature], *, label: str, provenance: LayerProvenance):
        problems: list = []
        if not features:
            problems.append("no features")
        codes = [f.code for f in features]
        for c in sorted({c for c in codes if codes.count(c) > 1}):
            problems.append(f"duplicate province code {c!r}")
        for f in features:
            _check_geom(f.geometry, f"province {f.code!r}", problems)
        if problems:
            raise LayerBuildError("; ".join(problems))
        feats = sorted(features, key=lambda f: f.code)
        self.features = tuple(ProvinceFeature(f.code, f.name, f.geometry) for f in feats)
        self.geoms = _prepared([f.geometry for f in self.features])
        self.label, self.provenance = label, provenance
        self.content_sha256 = _content_hash((f.code, f.geometry) for f in self.features)
        self.feature_count = len(self.features)

    @classmethod
    def from_geojson(cls, obj: dict, *, label: str, provenance: LayerProvenance, name_prop: str) -> "ProvinceLayer":
        """Build from a GeoJSON FeatureCollection. The province CODE is resolved from the NAME via province_codes; a code column in the file is ignored.
        Ambiguous / unknown / duplicate names fail the build (reported together)."""
        if not isinstance(obj, dict) or obj.get("type") != "FeatureCollection":
            raise LayerBuildError("expected a GeoJSON FeatureCollection")
        problems, feats, seen = [], [], {}
        for i, f in enumerate(obj.get("features") or []):
            name = (f.get("properties") or {}).get(name_prop)
            r = province_codes.resolve_name(name)
            if not r.resolved:
                problems.append(f"feature {i}: name {name!r} is {r.status} ({r.note or 'no match'})")
                continue
            if r.code in seen:
                problems.append(f"feature {i}: {name!r} resolves to code {r.code} already used by feature {seen[r.code]}")
                continue
            seen[r.code] = i
            try:
                geom = shape(f["geometry"])
            except Exception as e:      # noqa: BLE001 - reported with the others
                problems.append(f"feature {i}: unreadable geometry ({type(e).__name__})")
                continue
            feats.append(ProvinceFeature(r.code, province_codes.BY_CODE[r.code].official_name, geom))
        if problems:
            raise LayerBuildError("; ".join(problems))
        return cls(feats, label=label, provenance=provenance)


class LandLayer(_Layer):
    role = "L2"

    def __init__(self, features: Sequence[LandFeature], *, label: str, provenance: LayerProvenance, domestic_country_code: str = "IDN"):
        problems: list = []
        if not features:
            problems.append("no features")
        for f in features:
            if not f.country_code or not isinstance(f.country_code, str):
                problems.append("a feature has no country code")
            _check_geom(f.geometry, f"land {f.country_code!r}", problems)
        if features and domestic_country_code not in {f.country_code for f in features}:
            problems.append(f"no land feature for the domestic country {domestic_country_code!r}")
        if problems:
            raise LayerBuildError("; ".join(problems))
        feats = sorted(features, key=lambda f: (f.country_code, shapely.to_wkb(f.geometry)))
        self.features = tuple(feats)
        self.geoms = _prepared([f.geometry for f in self.features])
        self.domestic_country_code = domestic_country_code
        self.label, self.provenance = label, provenance
        self.content_sha256 = _content_hash((f.country_code, f.geometry) for f in self.features)
        self.feature_count = len(self.features)

    @classmethod
    def from_geojson(cls, obj: dict, *, label: str, provenance: LayerProvenance, country_prop: str, domestic_country_code: str = "IDN") -> "LandLayer":
        if not isinstance(obj, dict) or obj.get("type") != "FeatureCollection":
            raise LayerBuildError("expected a GeoJSON FeatureCollection")
        feats, problems = [], []
        for i, f in enumerate(obj.get("features") or []):
            cc = (f.get("properties") or {}).get(country_prop)
            try:
                feats.append(LandFeature(cc, shape(f["geometry"])))
            except Exception as e:      # noqa: BLE001
                problems.append(f"feature {i}: unreadable geometry ({type(e).__name__})")
        if problems:
            raise LayerBuildError("; ".join(problems))
        return cls(feats, label=label, provenance=provenance, domestic_country_code=domestic_country_code)


class MaritimeLayer(_Layer):
    """L3. Zones come from an authoritative source chosen by the caller; there is NO constructor from province polygons and none is planned."""
    role = "L3"

    def __init__(self, zones: Sequence[tuple], *, label: str, provenance: LayerProvenance):
        problems: list = []
        if not zones:
            problems.append("no zones")
        for z, g in zones:
            if not z:
                problems.append("a zone has no label")
            _check_geom(g, f"zone {z!r}", problems)
        if problems:
            raise LayerBuildError("; ".join(problems))
        self.zones = tuple(sorted(zones, key=lambda t: (t[0], shapely.to_wkb(t[1]))))
        self.geoms = _prepared([g for _, g in self.zones])
        self.label, self.provenance = label, provenance
        self.content_sha256 = _content_hash(self.zones)
        self.feature_count = len(self.zones)


class WaterMaskLayer(_Layer):
    """L4. Polygons that are water at a scale finer than L2. Optional; when absent nothing is inferred from its absence."""
    role = "L4"

    def __init__(self, water_polygons: Sequence, *, label: str, provenance: LayerProvenance):
        problems: list = []
        if not water_polygons:
            problems.append("no polygons")
        for i, g in enumerate(water_polygons):
            _check_geom(g, f"water polygon {i}", problems)
        if problems:
            raise LayerBuildError("; ".join(problems))
        self.polygons = tuple(sorted(water_polygons, key=lambda g: shapely.to_wkb(g)))
        self.geoms = _prepared(list(self.polygons))
        self.label, self.provenance = label, provenance
        self.content_sha256 = _content_hash(("w", g) for g in self.polygons)
        self.feature_count = len(self.polygons)


@dataclass(frozen=True)
class LayerSet:
    """The layers a classification run uses. L1 and L2 are required for any classification; L3 and L4 are optional. A missing layer is a visible state, never a fallback."""
    l1: Optional[ProvinceLayer] = None
    l2: Optional[LandLayer] = None
    l3: Optional[MaritimeLayer] = None
    l4: Optional[WaterMaskLayer] = None

    def versions(self) -> dict:
        return {r: (getattr(self, a).version if getattr(self, a) is not None else None) for r, a in (("L1", "l1"), ("L2", "l2"), ("L3", "l3"), ("L4", "l4"))}

    def version_with(self, params_fingerprint: str) -> str:
        """Layer-set version = hash(layer versions + parameter fingerprint), as in docs/TERRITORIAL_CLASSIFICATION_DESIGN.md section 13."""
        blob = json.dumps({"layers": self.versions(), "parameters": params_fingerprint}, sort_keys=True)
        return "ls-" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]

    def provenance(self) -> list:
        out = []
        for r, a in (("L1", "l1"), ("L2", "l2"), ("L3", "l3"), ("L4", "l4")):
            lay = getattr(self, a)
            out.append({"role": r, "present": lay is not None, **(lay.describe() if lay is not None else {})})
        return out
