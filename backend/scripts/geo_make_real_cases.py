"""Generate the P3.2a.1 real-world benchmark case table from LOCAL reference files (offline: no network, no database, no .env). Deterministic: same inputs, same output.

    python -m scripts.geo_make_real_cases --data-dir DIR --out geo/real_world_sets.py

DIR must contain (obtained by the user / the sandbox, NEVER bundled): ne511/ne_10m_admin_0_countries.geojson, ne511/ne_10m_land.geojson, ne512/ne_10m_populated_places.geojson,
legacy/indonesia-38-provinces.geojson. The output holds POINTS and LABELS only (no geometry): ids, coordinates, category, truth kind, truth source, confidence, reference version, split.

Ground-truth kinds (the `independence` column says how independent each is; NONE of them is a field survey):
  SECONDARY_ATTRIBUTE   NE populated-places v5.1.2: the place's country / province comes from ITS ATTRIBUTES, not from any polygon, so the engine's layers do not decide the truth.
  MARGIN_BASED          open sea >= 50 km from every NE10 land polygon: true under any plausible layer (margin far larger than the data's resolution).
  SELF_REFERENCE        points on shared province edges of the legacy file: truth is derived from the layer under test (a self-consistency check, NOT independent).
  UNSCORED_STRESS       points sampled in bands along coast / border: truth UNKNOWN (the reference itself is not accurate at that scale); used only for sensitivity.
Splits: places by a hash of the NE id (every 4th held out as acceptance); sampled strata by separate seeds (development 20261102, acceptance 20261103)."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Point, box, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from geo import province_codes

C0 = (-2.5, 118.0)                      # centre of the local azimuthal-equidistant plane (selection of sampling bands only; the engine uses ellipsoidal distances)
R = 6371008.8
BBOX = box(94.0, -12.0, 142.0, 8.0)
FOREIGN = {"PNG": "Papua New Guinea", "TLS": "Timor-Leste", "MYS": "Malaysia", "BRN": "Brunei"}
EDITION_GROUPS = (("91", "93", "94", "95"), ("92", "96"), ("64", "65"))          # provinces split after the NE data vintage: truth is a SET of codes (edition conflict, kept explicit)
ADM1_EDITION_SETS = {"Papua": ("91", "93", "94", "95"), "Irian Jaya Barat": ("92", "96"), "Kalimantan Timur": ("64", "65")}
DEV_SEED, ACC_SEED = 20261102, 20261103


def fwd(lon, lat):
    p0, l0 = math.radians(C0[0]), math.radians(C0[1])
    p, l = np.radians(lat), np.radians(lon)
    cc = np.sin(p0) * np.sin(p) + np.cos(p0) * np.cos(p) * np.cos(l - l0)
    c = np.arccos(np.clip(cc, -1, 1))
    k = np.where(c == 0, 1.0, c / np.where(np.sin(c) == 0, 1, np.sin(c)))
    return R * k * np.cos(p) * np.sin(l - l0), R * k * (np.cos(p0) * np.sin(p) - np.sin(p0) * np.cos(p) * np.cos(l - l0))


def inv(x, y):
    p0, l0 = math.radians(C0[0]), math.radians(C0[1])
    rho = np.hypot(x, y)
    c = rho / R
    safe = np.where(rho == 0, 1, rho)
    p = np.arcsin(np.clip(np.cos(c) * math.sin(p0) + np.where(rho == 0, 0, y * np.sin(c) * math.cos(p0) / safe), -1, 1))
    l = l0 + np.arctan2(x * np.sin(c), rho * math.cos(p0) * np.cos(c) - y * math.sin(p0) * np.sin(c))
    return np.degrees(l), np.degrees(p)


def proj(g):
    return shapely.transform(g, lambda c: np.column_stack(fwd(c[:, 0], c[:, 1])))


def unproj_xy(x, y):
    lo, la = inv(np.array([x]), np.array([y]))
    return float(la[0]), float(lo[0])


def valid(g):
    return g if g.is_valid else make_valid(g)


def sample_in(poly, n, rng, tries=200000):
    out, minx, miny, maxx, maxy = [], *poly.bounds
    shapely.prepare(poly)
    t = 0
    while len(out) < n and t < tries:
        xs, ys = rng.uniform(minx, maxx, 512), rng.uniform(miny, maxy, 512)
        mask = shapely.contains_xy(poly, xs, ys)
        out += [(float(x), float(y)) for x, y in zip(xs[mask], ys[mask])]
        t += 512
    if len(out) < n:
        raise RuntimeError("could not sample enough points in the band")
    return out[:n]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    d = a.data_dir
    load = lambda p: json.loads((d / p).read_text(encoding="utf-8"))
    adm0 = load("ne511/ne_10m_admin_0_countries.geojson")["features"]
    by = {}
    for f in adm0:
        by.setdefault(f["properties"]["ADM0_A3"], []).append(valid(shape(f["geometry"])))
    idn = valid(unary_union(by["IDN"]))
    foreign_land = {c: valid(unary_union(by[c])) for c in FOREIGN}
    land = valid(unary_union([shape(f["geometry"]) for f in load("ne511/ne_10m_land.geojson")["features"]]))
    land_bb = land.intersection(BBOX)
    idn_p, land_p = proj(idn), proj(land_bb)
    cases = []

    def add(**kw):
        cases.append(kw)

    # ---- 1. populated places (SECONDARY attributes), split by hash ----
    pp = load("ne512/ne_10m_populated_places.geojson")["features"]
    idn_parts = [(p, shapely.area(proj(p)) / 1e6) for p in (idn.geoms if idn.geom_type == "MultiPolygon" else [idn])]
    idn_parts_p = [(proj(p), a) for p, a in idn_parts]
    coast_p = idn_p.boundary
    foreign_p = {c: proj(g) for c, g in foreign_land.items()}
    for f in sorted(pp, key=lambda f: f["properties"]["NE_ID"]):
        pr = f["properties"]
        c3 = pr["ADM0_A3"]
        if c3 != "IDN" and c3 not in FOREIGN:
            continue
        lon, lat = f["geometry"]["coordinates"]
        if not BBOX.contains(Point(lon, lat)):
            continue
        x, y = fwd(np.array([lon]), np.array([lat]))
        pt = Point(float(x[0]), float(y[0]))
        h = int(hashlib.sha256(str(pr["NE_ID"]).encode()).hexdigest()[:8], 16)
        split = "acceptance" if h % 4 == 0 else "development"
        idn_d = idn_p.distance(pt) / 1000.0
        if c3 == "IDN":
            near_part_area = min(idn_parts_p, key=lambda t: t[0].distance(pt))[1]
            on_land = bool(idn_p.covers(pt))
            coast_km = coast_p.distance(pt) / 1000.0
            border_km = min(foreign_p[c].distance(pt) for c in foreign_p) / 1000.0
            cat = "small_island" if near_part_area < 5000 else ("coastal" if (coast_km < 5 or not on_land) else "inland")
            if border_km < 25 and cat != "small_island":
                cat = "country_border"
            prov_name = pr["ADM1NAME"]
            r = province_codes.resolve_name(prov_name)
            expected = ADM1_EDITION_SETS.get(prov_name) or ((r.code,) if r.code else ())
            add(id=f"ne512-{pr['NE_ID']}", name=pr["NAME"], lat=lat, lon=lon, category=cat, truth_kind="IDN_LAND", truth_country="IDN", expected_provinces=expected,
                independence="SECONDARY_ATTRIBUTE", truth_source=f"NE populated places v5.1.2 attribute ADM0_A3=IDN, ADM1NAME={prov_name!r}", confidence="MEDIUM",
                coordinate_source="NE populated places v5.1.2 geometry (SECONDARY)", split=split,
                note=f"island_area_km2~{near_part_area:.0f}; on_NE10_IDN_land={on_land}; coast_km={coast_km:.1f}; foreign_border_km={border_km:.1f}; edition_set={'yes' if prov_name in ADM1_EDITION_SETS else 'no'}")
        else:
            cat = "border_foreign" if idn_d < 25 else "neighbour_land"
            add(id=f"ne512-{pr['NE_ID']}", name=pr["NAME"], lat=lat, lon=lon, category=cat, truth_kind="FOREIGN_LAND", truth_country=c3, expected_provinces=(),
                independence="SECONDARY_ATTRIBUTE", truth_source=f"NE populated places v5.1.2 attribute ADM0_A3={c3}", confidence="MEDIUM",
                coordinate_source="NE populated places v5.1.2 geometry (SECONDARY)", split=split, note=f"IDN_land_km={idn_d:.1f}")

    # ---- 2. open sea (margin-based truth) ----
    region_p = proj(BBOX)
    sea_p = region_p.difference(land_p.buffer(50000))
    for seed, split, n in ((DEV_SEED, "development", 40), (ACC_SEED, "acceptance", 40)):
        rng = np.random.default_rng(seed)
        for i, (x, y) in enumerate(sample_in(sea_p, n, rng)):
            la, lo = unproj_xy(x, y)
            add(id=f"p32a1-sea-{split[:3]}-{i:03d}", name=f"open sea {i}", lat=round(la, 5), lon=round(lo, 5), category="sea", truth_kind="WATER", truth_country=None, expected_provinces=(),
                independence="MARGIN_BASED", truth_source="at least 50 km from every NE 10m land polygon (NE land v5.1.1)", confidence="HIGH", coordinate_source=f"seeded sample {seed}",
                split=split, note="")

    # ---- 3. stress bands (truth UNKNOWN; sensitivity only) ----
    others_p = unary_union([proj(valid(unary_union(by[c]))) for c in FOREIGN]) if FOREIGN else None
    strata = {"onshore_0_3km": idn_p.intersection(coast_p.buffer(3000)), "offshore_0_2km": coast_p.buffer(2000).difference(land_p)}
    for c, g in foreign_p.items():
        shared = idn_p.boundary.intersection(g.boundary.buffer(30))
        if shared.is_empty:
            continue
        strata[f"idn_side_0_3km_{c}"] = idn_p.intersection(shared.buffer(3000))
        strata[f"foreign_side_0_3km_{c}"] = g.intersection(shared.buffer(3000)).difference(idn_p.buffer(1))
    for name, poly in sorted(strata.items()):
        if poly.is_empty:
            continue
        for seed, split, n in ((DEV_SEED, "development", 30), (ACC_SEED, "acceptance", 30)):
            rng = np.random.default_rng(int(hashlib.sha256(f"{seed}-{name}".encode()).hexdigest()[:8], 16))
            for i, (x, y) in enumerate(sample_in(poly, n, rng)):
                la, lo = unproj_xy(x, y)
                add(id=f"p32a1-stress-{name}-{split[:3]}-{i:03d}", name=f"{name} {i}", lat=round(la, 5), lon=round(lo, 5), category="stress_" + name, truth_kind=None, truth_country=None,
                    expected_provinces=(), independence="UNSCORED_STRESS", truth_source="UNKNOWN: the reference itself is not accurate at this scale", confidence="NONE",
                    coordinate_source=f"seeded sample in band of NE10 v5.1.1 ({name})", split=split, note="")

    # ---- 4. provincial borders (SELF_REFERENCE: derived from the legacy file) ----
    leg = load("legacy/indonesia-38-provinces.geojson")["features"]
    provs = []
    for f in leg:
        r = province_codes.resolve_name(f["properties"]["PROVINSI"])
        provs.append((r.code, valid(shape(f["geometry"]))))
    pairs = []
    for i in range(len(provs)):
        for j in range(i + 1, len(provs)):
            (ca, ga), (cb, gb) = provs[i], provs[j]
            if not ga.intersects(gb):
                continue
            line = ga.boundary.intersection(gb.boundary)
            lines = [g for g in getattr(line, "geoms", [line]) if g.geom_type == "LineString" and g.length > 0]
            if not lines:
                continue
            best = max(lines, key=lambda g: g.length)
            pairs.append((tuple(sorted((ca, cb))), best.interpolate(0.5, normalized=True), best.length))
    pairs.sort(key=lambda t: t[0])
    for k, (pair, pt, ln) in enumerate(pairs):
        add(id=f"p32a1-edge-{pair[0]}-{pair[1]}", name=f"shared edge {pair[0]}/{pair[1]} (legacy file)", lat=round(pt.y, 6), lon=round(pt.x, 6), category="provincial_border", truth_kind="IDN_LAND",
            truth_country="IDN", expected_provinces=pair, independence="SELF_REFERENCE", truth_source="midpoint of the longest shared boundary of two provinces IN THE LEGACY FILE (derived from the layer under test)",
            confidence="NONE", coordinate_source="legacy file geometry", split="development" if k % 2 == 0 else "acceptance", note="")

    # ---- 5. invalid coordinates ----
    for i, (la, lo) in enumerate(((0.0, 0.0), (float("nan"), 110.0), (95.0, 110.0), (-1.0, 200.0))):
        add(id=f"p32a1-invalid-{i}", name=f"invalid {i}", lat=la, lon=lo, category="invalid_coordinates", truth_kind="INVALID", truth_country=None, expected_provinces=(), independence="BY_DEFINITION",
            truth_source="not a valid coordinate by definition", confidence="HIGH", coordinate_source="constant", split="development" if i % 2 == 0 else "acceptance", note="")

    cases.sort(key=lambda c: c["id"])
    keys = ["id", "name", "lat", "lon", "category", "truth_kind", "truth_country", "expected_provinces", "independence", "truth_source", "confidence", "coordinate_source", "split", "note"]
    def lit(v):
        return "float('nan')" if isinstance(v, float) and math.isnan(v) else repr(v)

    rows = ",\n".join("    (" + ", ".join(lit(c[k]) for k in keys) + ")" for c in cases)
    body = f'"""GENERATED by scripts/geo_make_real_cases.py (P3.2a.1): POINTS and LABELS only, no geometry. Do not edit by hand; changes go through the changelog in docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md."""\n' \
           f"COLUMNS = {tuple(keys)!r}\nROWS = (\n{rows},\n)\n"
    a.out.write_text(body, encoding="utf-8", newline="\n")
    by_split = {}
    for c in cases:
        by_split[(c["split"], c["independence"])] = by_split.get((c["split"], c["independence"]), 0) + 1
    print(f"{len(cases)} cases; sha256 of the file: {hashlib.sha256(body.encode()).hexdigest()}")
    for k in sorted(by_split):
        print("  ", k, by_split[k])
    return 0


if __name__ == "__main__":
    sys.exit(main())
