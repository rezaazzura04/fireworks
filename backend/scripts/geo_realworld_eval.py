"""Run the P3.2a.1 real-world evaluation of the territorial engine on LOCAL reference files (offline; no network, database or .env). EVALUATION ONLY: it does not change the engine,
does not adopt any tolerance, and writes a JSON report; layer data is read, never modified or bundled.

    python -m scripts.geo_realworld_eval --data-dir DIR --split development --out dev.json
    python -m scripts.geo_realworld_eval --data-dir DIR --split acceptance --frozen-grid-sha256 H1 --frozen-acceptance-sha256 H2 --out acc.json

Protocol: the tolerance GRID below is fixed in code (its hash is printed); development runs explore, acceptance runs REFUSE to start unless the hashes of the frozen grid and of the frozen
acceptance cases are given and match: the acceptance set cannot be used to choose a grid. Every configuration is reported; none is selected. Exit codes: 0 ran, 2 cannot run / protocol refused."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import box, shape
from shapely.validation import make_valid

from geo import evaluation as ev, geometry_validation as gv, province_codes, territory as T
from geo.benchmark_cases import real_world_cases
from geo.layers import LandFeature, LandLayer, LayerProvenance, LayerSet, ProvinceFeature, ProvinceLayer

REGION = box(90.0, -15.0, 146.0, 12.0)
GRID = {                                   # EXPERIMENT GRID. None of these is adopted; they are inputs.
    "C0_unset": dict(),
    "C1_1km": dict(t_land_m=1000.0, t_gap_m=500.0, t_coast_m=500.0, t_border_m=1000.0),
    "C2_p31_candidate_3km": dict(t_land_m=3000.0, t_gap_m=500.0, t_coast_m=1000.0, t_border_m=3000.0),
    "C3_5km": dict(t_land_m=5000.0, t_gap_m=500.0, t_coast_m=2000.0, t_border_m=5000.0),
    "C4_10km": dict(t_land_m=10000.0, t_gap_m=500.0, t_coast_m=5000.0, t_border_m=10000.0),
}
PERTURB_M = (100.0, 500.0, 1000.0)


def grid_sha256() -> str:
    return hashlib.sha256(json.dumps(GRID, sort_keys=True).encode()).hexdigest()


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def polys(g):
    parts = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", [g]))
    out = []
    for p in parts:
        if p.geom_type == "Polygon":
            out.append(p)
        elif p.geom_type == "MultiPolygon":
            out += list(p.geoms)
    return out[0] if len(out) == 1 else shapely.MultiPolygon(out)


def prov(source, licence, origin="REAL", redistribution="UNKNOWN", datum="WGS84 (ASSUMED; CRS84 member present)", note=""):
    return LayerProvenance(source=source, crs="EPSG:4326", datum=datum, licence_status=licence, origin=origin, redistribution=redistribution, note=note)


def build_legacy(path: Path, repair: str) -> tuple:
    d = json.loads(path.read_text(encoding="utf-8"))
    feats, info = [], []
    for f in d["features"]:
        r = province_codes.resolve_name(f["properties"]["PROVINSI"])
        g = shape(f["geometry"])
        if not g.is_valid:
            a0 = gv.area_km2(g)
            g2 = polys(make_valid(g)) if repair == "make_valid" else polys(g.buffer(0))
            info.append({"name": f["properties"]["PROVINSI"], "reason": shapely.is_valid_reason(g), "repair": repair, "area_change_pct": None if a0 == 0 else round((gv.area_km2(g2) - a0) / a0 * 100, 5)})
            g = g2
        feats.append(ProvinceFeature(r.code, province_codes.BY_CODE[r.code].official_name, g))
    layer = ProvinceLayer(feats, label=f"legacy38-{repair}", provenance=prov("indonesia-38-provinces.geojson re-acquired from the upstream URL documented in backend/data/boundaries/README.md; SHA-256 equals the pinned value; provenance UNVERIFIED",
                                                                              "UNKNOWN (repository states CC BY 4.0, its DATA_LICENSE.md warns the geometry may derive from third-party sources)", redistribution="NOT_ALLOWED",
                                                                              datum="WGS84 (ASSUMED; no crs member)", note=f"invalid geometries repaired with {repair}"))
    return layer, info


def build_ne_admin1(path: Path) -> ProvinceLayer:
    d = json.loads(path.read_text(encoding="utf-8"))
    feats = []
    for f in d["features"]:
        if f["properties"].get("adm0_a3") != "IDN":
            continue
        r = province_codes.resolve_name(f["properties"]["name"])
        feats.append(ProvinceFeature(r.code, province_codes.BY_CODE[r.code].official_name, shape(f["geometry"])))
    return ProvinceLayer(feats, label="NE-admin1-IDN", provenance=prov("Natural Earth admin-1 (10m) v5.1.1, official GitHub repo nvkelso/natural-earth-vector tag v5.1.1", "OFFICIAL: public domain (naturalearthdata.com/about/terms-of-use)", redistribution="ALLOWED"))


def build_ne_land(path: Path, label: str, version: str) -> LandLayer:
    d = json.loads(path.read_text(encoding="utf-8"))
    feats = []
    for f in d["features"]:
        g = shape(f["geometry"])
        if not g.is_valid:
            g = make_valid(g)
        if not g.intersects(REGION):
            continue
        c = polys(g.intersection(REGION))
        if c.is_empty:
            continue
        feats.append(LandFeature(f["properties"]["ADM0_A3"], c))
    return LandLayer(feats, label=label, provenance=prov(f"Natural Earth admin-0 countries {version}, official GitHub repo nvkelso/natural-earth-vector", "OFFICIAL: public domain (naturalearthdata.com/about/terms-of-use)",
                                                         redistribution="ALLOWED", note="features clipped to lon 90..146, lat -15..12 (region of interest); geometry inside the region unchanged"))


def load_cases(split: str):
    p = Path(__file__).resolve().parent.parent / "geo" / "real_world_sets.py"
    spec = importlib.util.spec_from_file_location("real_world_sets", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    rows = [dict(zip(m.COLUMNS, r)) for r in m.ROWS]
    if split != "both":
        rows = [r for r in rows if r["split"] == split]
    return rows


def documented_cases():
    """The 23 cases documented in P3.1 / P3.2a: author expectation, ground_truth UNKNOWN: reported apart, never in the scored headline."""
    groups = {c: g for g in ((("91", "93", "94", "95")), ("92", "96"), ("64", "65")) for c in g}
    out = []
    for c in real_world_cases():
        exp = ()
        if c.expected_province_code:
            exp = groups.get(c.expected_province_code, (c.expected_province_code,))
        out.append({"id": "doc-" + c.case_id, "name": c.name, "lat": c.lat, "lon": c.lon, "category": "documented_" + c.category, "truth_kind": c.expected_kind, "truth_country": c.expected_country,
                    "expected_provinces": exp, "independence": "AUTHOR_EXPECTATION_GROUND_TRUTH_UNKNOWN", "split": "development", "coordinate_source": c.coordinate_status})
    return out


def shift(lat, lon, metres, seed_key):
    if not (isinstance(lat, float) and math.isfinite(lat) and math.isfinite(lon)) or abs(lat) > 89:
        return lat, lon
    b = int(hashlib.sha256(seed_key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * 2 * math.pi
    return lat + metres * math.cos(b) / 110574.0, lon + metres * math.sin(b) / (111320.0 * math.cos(math.radians(lat)))


def run(cases, layers: LayerSet, params: T.Parameters, shift_m: float = 0.0):
    rows = []
    for c in cases:
        la, lo = c["lat"], c["lon"]
        if shift_m:
            la, lo = shift(la, lo, shift_m, c["id"])
        r = T.classify_point(la, lo, layers, params)
        j = ev.judge(c["truth_kind"], c["expected_provinces"], r)
        rows.append({"id": c["id"], "category": c["category"], "independence": c["independence"], "truth_kind": c["truth_kind"], "class": r.territory_class, "province_code": r.province_code,
                     "nearest_province_code": r.nearest_province_code, "country_code": r.country_code, "flags": list(r.flags), "step": r.precedence_step, **j})
    return rows


def by_group(rows):
    out = {"ALL": ev.summarise(rows)}
    for g in sorted({r["independence"] for r in rows}):
        out["indep:" + g] = ev.summarise([r for r in rows if r["independence"] == g])
    for g in sorted({r["category"] for r in rows}):
        out["cat:" + g] = ev.summarise([r for r in rows if r["category"] == g])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--split", choices=("development", "acceptance"), required=True)
    ap.add_argument("--frozen-grid-sha256")
    ap.add_argument("--frozen-acceptance-sha256")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=None, help="timing / debugging only: use the first N cases")
    ap.add_argument("--no-sensitivity", action="store_true")
    a = ap.parse_args(argv)
    d = a.data_dir
    cases = load_cases(a.split)
    if a.split == "acceptance":
        canon = json.dumps([[r["id"], repr(r["lat"]), repr(r["lon"]), r["category"], r["truth_kind"], r["truth_country"], list(r["expected_provinces"]), r["independence"]] for r in sorted(cases, key=lambda r: r["id"])], sort_keys=True)
        h = hashlib.sha256(canon.encode()).hexdigest()
        if a.frozen_grid_sha256 != grid_sha256() or a.frozen_acceptance_sha256 != h:
            print(f"REFUSED: acceptance needs the frozen grid hash ({grid_sha256()}) and the frozen acceptance-case hash ({h}); both must be given and equal the current ones", file=sys.stderr)
            return 2
    else:
        cases = cases + documented_cases()
    if a.limit:
        cases = cases[: a.limit]
    needed = ["legacy/indonesia-38-provinces.geojson", "ne511/ne_10m_admin_0_countries.geojson", "ne511/ne_10m_admin_1_states_provinces.geojson", "ne511/ne_50m_admin_0_countries.geojson",
              "ne500/ne_10m_admin_0_countries.geojson", "ne511/ne_10m_admin_0_countries_idn.geojson"]
    missing = [n for n in needed if not (d / n).exists()]
    if missing:
        print("cannot run, missing local files (NOT AVAILABLE, no substitute is looked for): " + ", ".join(missing), file=sys.stderr)
        return 2
    hashes = {n: sha_file(d / n) for n in needed}
    leg_mv, rep_mv = build_legacy(d / needed[0], "make_valid")
    leg_b0, rep_b0 = build_legacy(d / needed[0], "buffer0")
    ne_a1 = build_ne_admin1(d / needed[2])
    l2_10 = build_ne_land(d / needed[1], "NE10-v5.1.1", "10m v5.1.1")
    l2_50 = build_ne_land(d / needed[3], "NE50-v5.1.1", "50m v5.1.1")
    l2_500 = build_ne_land(d / needed[4], "NE10-v5.0.0", "10m v5.0.0")
    l2_pov = build_ne_land(d / needed[5], "NE10-IDNPOV-v5.1.1", "10m v5.1.1 Indonesia point-of-view")
    sets = {"A_legacy38+NE10": LayerSet(l1=leg_mv, l2=l2_10), "B_NEadmin1+NE10": LayerSet(l1=ne_a1, l2=l2_10), "C_legacy38+NE50": LayerSet(l1=leg_mv, l2=l2_50)}
    extra = {"E_legacy38+NE10v5.0.0": LayerSet(l1=leg_mv, l2=l2_500), "F_legacy38+NE10_IDN_POV": LayerSet(l1=leg_mv, l2=l2_pov), "G_legacy38(buffer0)+NE10": LayerSet(l1=leg_b0, l2=l2_10)}
    report = {"split": a.split, "n_cases": len(cases), "grid": GRID, "grid_sha256": grid_sha256(), "input_sha256": hashes, "layer_versions": {k: v.versions() for k, v in {**sets, **extra}.items()},
              "legacy_repairs": {"make_valid": rep_mv, "buffer0": rep_b0}, "runs": {}, "sensitivity": {}}
    raw = {}
    for sname, ls in sets.items():
        for cname, kw in GRID.items():
            rows = run(cases, ls, T.Parameters(**kw))
            raw[(sname, cname)] = rows
            report["runs"][f"{sname}|{cname}"] = by_group(rows)
            print(f"  ran {sname} | {cname}: {len(rows)} cases", flush=True)
    if not a.no_sensitivity:
        base_s, base_c = "A_legacy38+NE10", "C2_p31_candidate_3km"
        base = raw[(base_s, base_c)]
        p2 = T.Parameters(**GRID[base_c])
        sens = report["sensitivity"]
        sens["resolution_NE10_vs_NE50 (L1 legacy, config C2)"] = ev.compare_runs(base, raw[("C_legacy38+NE50", base_c)])
        sens["L1_source_legacy38_vs_NEadmin1 (L2 NE10, config C2)"] = ev.compare_runs(base, raw[("B_NEadmin1+NE10", base_c)])
        for nm, ls in extra.items():
            rows = run(cases, ls, p2)
            sens[f"{nm} vs A (config C2)"] = ev.compare_runs(base, rows)
            raw[(nm, base_c)] = rows
        for m in PERTURB_M:
            rows = run(cases, sets[base_s], p2, shift_m=m)
            sens[f"coordinate perturbation {int(m)} m (random bearing, seeded; A, C2)"] = {**ev.compare_runs(base, rows), "by_category": {
                cat: ev.compare_runs([r for r in base if r["category"] == cat], [r for r in rows if r["category"] == cat])["class_changed_pct"] for cat in sorted({r["category"] for r in base})}}
        # tolerance sensitivity: transitions of the same cases between configs (layer set A)
        sens["tolerance_C0_vs_C2 (A)"] = ev.compare_runs(raw[(base_s, "C0_unset")], base)
        sens["tolerance_C2_vs_C4 (A)"] = ev.compare_runs(base, raw[(base_s, "C4_10km")])
        # risk indicator on UNSCORED border bands: share of foreign-side stress points that a layer set claims as Indonesian
        risk = {}
        for (sname, cname), rows in raw.items():
            fs = [r for r in rows if r["category"].startswith("stress_foreign_side")]
            if fs:
                risk[f"{sname}|{cname}"] = {"n": len(fs), "claims_indonesia": sum(1 for r in fs if ev.claims_indonesia(r["class"])), "ambiguous": sum(1 for r in fs if r["class"] == T.COASTAL_AMBIGUOUS)}
        sens["foreign_side_stress_points_claimed_Indonesian (NE10 foreign by its own reference; indicator, not an error rate)"] = risk
    a.out.write_text(json.dumps(report, sort_keys=True, indent=1, ensure_ascii=False, default=str, allow_nan=False) + "\n", encoding="utf-8")
    print(f"written {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
