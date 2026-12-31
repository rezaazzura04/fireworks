"""Synthetic boundary-file builders for tests (never real data)."""
import json
import math

from app.control_points import CONTROL_POINTS

COASTAL = {"Papua": "Jayapura", "Maluku": "Ambon", "Bengkulu": "Bengkulu"}   # provinces whose ONLY control point is coastal
PAD = 0.02


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


def build(*, shift_coastal=0.0, drop=(), extra=(), rename=None, swap=None, remove_point=None, sea_into=None, far=False, swap_axes=False):
    """38 tight squares around each province's control points (valid, geographically correct unless a flaw is requested)."""
    pts: dict[str, list[tuple[float, float]]] = {}
    for n, la, lo, exp, _ in CONTROL_POINTS:
        pts.setdefault(exp, []).append((la, lo))
    feats = []
    for name, ps in pts.items():
        if name in drop:
            continue
        la0, la1, lo0, lo1 = min(p[0] for p in ps) - PAD, max(p[0] for p in ps) + PAD, min(p[1] for p in ps) - PAD, max(p[1] for p in ps) + PAD
        if name in COASTAL and shift_coastal:
            lo0, lo1 = lo0 + shift_coastal + PAD, lo1 + shift_coastal + PAD     # the control point ends up `shift_coastal` degrees outside
        if remove_point and name == remove_point:
            lo0, lo1 = lo0 + 1.0, lo1 + 1.0
        if sea_into and name == sea_into[0]:
            la1 = sea_into[1]
        if far:
            lo0, lo1, la0, la1 = 10 + lo0 / 100, 10 + lo1 / 100, 5 + la0 / 100, 5 + la1 / 100   # a valid file, but in Africa
        ring = rect(lo0, la0, lo1, la1)
        if swap_axes:
            ring = [[y, x] for x, y in ring]
        feats.append({"type": "Feature", "properties": {"PROVINSI": (rename or {}).get(name, name)}, "geometry": {"type": "Polygon", "coordinates": [ring]}})
    for k, nm in enumerate(extra):
        feats.append({"type": "Feature", "properties": {"PROVINSI": nm}, "geometry": {"type": "Polygon", "coordinates": [rect(20 + k, 5, 20.5 + k, 5.5)]}})
    if swap:
        a, b = [next(f for f in feats if f["properties"]["PROVINSI"] == n) for n in swap]
        a["geometry"], b["geometry"] = b["geometry"], a["geometry"]
    return {"type": "FeatureCollection", "features": feats}


def write(tmp_path, fc, name="p.geojson"):
    p = tmp_path / name
    p.write_text(json.dumps(fc))
    return str(p)


def curved_bowtie(x0=110.0, y0=0.0, size=2.0, n=24, bulge=0.15):
    """A self-intersecting ring whose four sides are gently CURVED with many vertices (a collinear-point fixture would hide simplification)."""
    corners = [(x0, y0), (x0 + size, y0 + size), (x0 + size, y0), (x0, y0 + size), (x0, y0)]
    ring = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        for k in range(n):
            t = k / n
            ring.append([ax + (bx - ax) * t + bulge * math.sin(math.pi * t) * 0.5, ay + (by - ay) * t + bulge * math.sin(math.pi * t)])
    ring.append(ring[0])
    return ring
