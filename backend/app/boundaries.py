"""Administrative boundary loading, validation and point-in-polygon attribution.

Rules: a detection is attributed to a province ONLY if its point lies inside (or on the edge of) that
province's polygon; optionally also if it is within PROVINCE_SNAP_KM of one (opt-in, recorded in the version
string). Otherwise it stays unattributed (None) - never guessed. Invalid geometries are repaired in memory
only (the file is never modified) and counted."""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import mapping, shape
from shapely.strtree import STRtree
from shapely.validation import make_valid

from .config import Settings

log = logging.getLogger("ifi.boundaries")
KM_PER_DEG = 111.0  # adequate for Indonesia (|lat| < 12 deg: cos error < 2.2 %)


class BoundaryError(ValueError):
    pass


@dataclass
class Boundaries:
    names: list[str]
    geoms: list
    tree: STRtree
    version: str
    snap_km: float
    repaired: int
    path: Path
    raw: bytes            # the source file, byte for byte (provenance; never modified, never served when repairs were needed)
    vertices: int
    sha256: str = ""      # full SHA-256 of `raw`
    geojson_bytes: bytes = b""   # what GET /api/boundaries/provinces serves: all geometries valid
    repaired_names: tuple = ()

    @classmethod
    def from_file(cls, path: Path, name_prop: str = "PROVINSI", snap_km: float = 0.0) -> "Boundaries":
        raw = Path(path).read_bytes()
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise BoundaryError(f"not valid JSON: {exc}") from None
        if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not data.get("features"):
            raise BoundaryError("must be a non-empty GeoJSON FeatureCollection")
        crs = (((data.get("crs") or {}).get("properties") or {}).get("name") or "")
        if crs and not any(t in crs.upper() for t in ("CRS84", "4326")):
            raise BoundaryError(f"CRS {crs!r} is not WGS84 lon/lat; reproject the file first")
        names, geoms, repaired, vertices, out_features, repaired_names = [], [], 0, 0, [], []
        for i, f in enumerate(data["features"]):
            name = ((f or {}).get("properties") or {}).get(name_prop)
            if not isinstance(name, str) or not name.strip():
                raise BoundaryError(f"feature {i}: missing/empty property {name_prop!r}")
            if name in names:
                raise BoundaryError(f"duplicate province name {name!r}")
            try:
                g = shape(f["geometry"])
            except Exception as exc:  # noqa: BLE001
                raise BoundaryError(f"{name}: bad geometry ({type(exc).__name__})") from None
            if g.geom_type not in ("Polygon", "MultiPolygon"):
                raise BoundaryError(f"{name}: geometry must be Polygon/MultiPolygon, got {g.geom_type}")
            minx, miny, maxx, maxy = g.bounds
            if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
                raise BoundaryError(f"{name}: coordinates outside lon/lat degrees (wrong CRS or swapped axes?)")
            out_geom = f["geometry"]  # untouched unless this feature needed repair
            if not g.is_valid:
                g = make_valid(g)
                polys = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon")]
                if not polys:
                    raise BoundaryError(f"{name}: geometry could not be repaired")
                g = shapely.union_all(polys)
                repaired += 1
                repaired_names.append(name.strip())
                out_geom = mapping(g)
            vertices += sum(len(p.exterior.coords) for p in shapely.get_parts(g))
            names.append(name.strip())
            geoms.append(g)
            out_features.append({**f, "geometry": out_geom})
        sha = hashlib.sha256(raw).hexdigest()
        version = f"{Path(path).stem}-{sha[:8]}" + (f"|snap{snap_km:g}km" if snap_km else "")
        if repaired:
            # A separate, VALID document for the map. Same features/properties/coordinates; only the repaired features differ.
            # The change is declared in a GeoJSON foreign member (CC BY asks for changes to be indicated).
            public = json.dumps({
                **{k: v for k, v in data.items() if k != "features"}, "features": out_features,
                "ifi_provenance": {"source_sha256": sha, "repaired_features": repaired_names,
                                   "note": "Source file unchanged. Geometries of the listed features were repaired (shapely.make_valid) because they contain self-intersections."},
            }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        else:
            public = raw  # nothing to change, so nothing to indicate: serve the source bytes as they are
        return cls(names, geoms, STRtree(geoms), version, snap_km, repaired, Path(path), raw, vertices, sha, public, tuple(repaired_names))

    def attribute_many(self, coords: list[tuple[float, float]]) -> list[str | None]:
        """coords = [(lat, lon), ...] -> province name or None, deterministic on shared borders (lowest index)."""
        if not coords:
            return []
        lat = np.array([c[0] for c in coords], dtype=float)
        lon = np.array([c[1] for c in coords], dtype=float)
        pts = shapely.points(lon, lat)
        out: list[str | None] = [None] * len(coords)
        pairs = self.tree.query(pts, predicate="intersects")  # [input_idx[], tree_idx[]]
        best: dict[int, int] = {}
        for qi, ti in zip(pairs[0].tolist(), pairs[1].tolist()):
            if qi not in best or ti < best[qi]:
                best[qi] = ti
        for qi, ti in best.items():
            out[qi] = self.names[ti]
        if self.snap_km > 0:
            deg = self.snap_km / KM_PER_DEG
            for qi in range(len(coords)):
                if out[qi] is None:
                    idx, dist = self.tree.query_nearest(pts[qi], max_distance=deg, return_distance=True, all_matches=False)
                    if len(idx):
                        out[qi] = self.names[int(idx[0])]
        return out

    def attribute(self, lat: float, lon: float) -> str | None:
        return self.attribute_many([(lat, lon)])[0]


def load_boundaries(s: Settings) -> tuple[Boundaries | None, str]:
    """Never raises: the API must keep working without boundaries. Returns (boundaries, status)."""
    if not s.provinces_enabled:
        return None, "disabled"
    if not s.province_file.exists():
        log.warning("province boundary file not found: %s", s.province_file)
        return None, "missing"
    try:
        b = Boundaries.from_file(s.province_file, s.province_name_property, s.province_snap_km)
    except (BoundaryError, OSError) as exc:
        log.error("province boundaries invalid: %s", exc)
        return None, f"invalid: {exc}"[:200]
    log.info("province boundaries loaded: %d features, version %s, %d repaired", len(b.names), b.version, b.repaired)
    return b, "ok"
