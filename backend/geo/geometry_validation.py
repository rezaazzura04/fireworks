"""Read-only validation of a boundary dataset given as a GeoJSON file (P3.2a). The source is opened for reading only and never modified.

Reports (deterministic JSON: sorted keys, no timestamps, input given by base name + SHA-256):
 feature and vertex counts; declared CRS and datum ASSUMPTION; coordinate range; per feature: empty / null geometry, validity of the ORIGINAL geometry and the kind of problem,
 the REPAIR as a separate object (make_valid, polygonal parts kept, non-polygonal parts counted), area before and after (km2, equal-area on the WGS84 authalic sphere),
 area change in percent; duplicate features (same geometry), duplicate and unresolvable province names, duplicate resolved codes.
A repaired geometry NEVER replaces the original in the report; `repair_geometry` returns a new object and the optional conversion writes to a separate output directory.
Dependencies: standard library + shapely."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Optional

import numpy as np
import shapely
from shapely.geometry import mapping, shape
from shapely.validation import explain_validity, make_valid

from . import province_codes

REPORT_VERSION = "geometry-report-p3.2a-1"
AUTHALIC_RADIUS_KM = 6371.0071809
WGS84_NAMES = {"urn:ogc:def:crs:ogc::crs84", "urn:ogc:def:crs:ogc:1.3:crs84", "epsg:4326", "urn:ogc:def:crs:epsg::4326", "crs84", "wgs84", "wgs 84"}
DEFAULT_MAX_AREA_CHANGE_PCT = 0.1       # candidate from docs/TERRITORIAL_CLASSIFICATION_DESIGN.md section 9; a parameter, NOT an adopted value (the CLI requires it to be stated or uses the flag default shown in --help)

EXIT_OK, EXIT_CHECKS_FAILED, EXIT_BAD_INPUT = 0, 1, 2


class InputError(Exception):
    """The input cannot be analysed at all (exit code 2)."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_geojson(path: Path) -> tuple:
    """(object, sha256). Opens the file read-only. Raises InputError for anything that is not a readable GeoJSON FeatureCollection."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as e:
        raise InputError(f"cannot read {p.name}: {type(e).__name__}") from e
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise InputError(f"{p.name} is not valid UTF-8 JSON") from e
    if not isinstance(obj, dict) or obj.get("type") != "FeatureCollection" or not isinstance(obj.get("features"), list):
        raise InputError("expected a GeoJSON FeatureCollection with a 'features' list")
    return obj, hashlib.sha256(raw).hexdigest()


def _iter_coords(g):
    if g is None or g.is_empty:
        return np.empty((0, 2))
    return shapely.get_coordinates(g)


def vertex_count(g) -> int:
    return 0 if g is None or g.is_empty else int(shapely.get_num_coordinates(g))


def area_km2(g) -> float:
    """Equal-area area on the WGS84 authalic sphere: x = R*lon, y = R*sin(lat) (Lambert cylindrical equal-area). For an INVALID polygon this is the plain
    shoelace result of the stored rings, reported only to measure the change caused by the repair; it is not a meaningful area."""
    if g is None or g.is_empty:
        return 0.0

    def fwd(c):
        out = np.array(c, dtype=float, copy=True)
        lon, lat = np.radians(out[:, 0]), np.radians(out[:, 1])
        out[:, 0] = AUTHALIC_RADIUS_KM * lon
        out[:, 1] = AUTHALIC_RADIUS_KM * np.sin(lat)
        return out

    return float(shapely.transform(g, fwd).area)


def _problem_kind(reason: str) -> str:
    return reason.split("[", 1)[0].strip() if reason else ""


def repair_geometry(g) -> tuple:
    """(repaired_polygonal_geometry_or_None, info). `make_valid`, then keep only polygonal parts; info counts what was dropped."""
    fixed = make_valid(g)
    dropped = 0
    if fixed.geom_type in ("Polygon", "MultiPolygon"):
        poly = fixed
    else:
        parts = [p for p in getattr(fixed, "geoms", [fixed])]
        polys = []
        for p in parts:
            if p.geom_type == "Polygon":
                polys.append(p)
            elif p.geom_type == "MultiPolygon":
                polys.extend(p.geoms)
            else:
                dropped += 1
        poly = None if not polys else (polys[0] if len(polys) == 1 else shapely.MultiPolygon(polys))
    return poly, {"method": "shapely.make_valid", "result_type_before_filtering": fixed.geom_type, "non_polygonal_parts_dropped": dropped}


def detect_crs(obj: dict, bounds: Optional[tuple]) -> dict:
    """RFC 7946 defines GeoJSON as WGS84 lon/lat; older files may carry a `crs` member. The datum is ALWAYS an assumption unless the producer states it elsewhere."""
    crs = obj.get("crs")
    in_range = bounds is not None and -180 <= bounds[0] and bounds[2] <= 180 and -90 <= bounds[1] and bounds[3] <= 90
    if crs is None:
        return {"declared": None, "status": "ASSUMED_WGS84_LONLAT" if in_range else "ASSUMED_BUT_COORDINATES_OUT_OF_RANGE",
                "datum_assumption": "WGS84 assumed (RFC 7946 default); the file does not state a datum", "supported": bool(in_range)}
    name = None
    if isinstance(crs, dict):
        props = crs.get("properties")
        name = props.get("name") if isinstance(props, dict) else None
    if isinstance(name, str) and name.strip().lower() in WGS84_NAMES and in_range:
        return {"declared": name, "status": "DECLARED_WGS84_LONLAT", "datum_assumption": "as declared (WGS84)", "supported": True}
    if isinstance(name, str) and name.strip().lower() in WGS84_NAMES:
        return {"declared": name, "status": "DECLARED_WGS84_BUT_COORDINATES_OUT_OF_RANGE", "datum_assumption": "contradicted by the coordinates", "supported": False}
    return {"declared": name if isinstance(name, str) else repr(crs)[:80], "status": "UNKNOWN_OR_UNSUPPORTED_CRS",
            "datum_assumption": "none: reproject OUTSIDE the engine to EPSG:4326 first", "supported": False}


def analyze(obj: dict, *, input_name: str, input_sha256: str, name_prop: Optional[str] = None, code_prop: Optional[str] = None,
            max_area_change_pct: float = DEFAULT_MAX_AREA_CHANGE_PCT, expected_features: Optional[int] = None, require_declared_crs: bool = False) -> dict:
    feats = obj["features"]
    report_features, geoms = [], []
    all_bounds = []
    for i, f in enumerate(feats):
        props = (f.get("properties") if isinstance(f, dict) else None) or {}
        name = props.get(name_prop) if name_prop else None
        code_in_file = props.get(code_prop) if code_prop else None
        row = {"index": i, "name": name, "code_in_file": code_in_file, "name_resolution": None, "geometry_type": None, "empty": False, "null_geometry": False, "unreadable": False,
               "vertices": 0, "valid": None, "invalid_reason": None, "problem_kind": None, "repair": None}
        if name_prop is not None:
            row["name_resolution"] = province_codes.resolve_name(name).to_dict()
        raw_g = f.get("geometry") if isinstance(f, dict) else None
        g = None
        if raw_g is None:
            row["null_geometry"] = True
        else:
            try:
                g = shape(raw_g)
            except Exception as e:      # noqa: BLE001 - reported, not raised
                row["unreadable"] = True
                row["invalid_reason"] = f"unreadable geometry ({type(e).__name__})"
        geoms.append(g)
        if g is not None:
            row["geometry_type"] = g.geom_type
            row["empty"] = bool(g.is_empty)
            row["vertices"] = vertex_count(g)
            if not g.is_empty:
                all_bounds.append(g.bounds)
                row["valid"] = bool(g.is_valid)
                if not row["valid"]:
                    reason = explain_validity(g)
                    row["invalid_reason"], row["problem_kind"] = reason, _problem_kind(reason)
                    fixed, info = repair_geometry(g)
                    a0 = area_km2(g)
                    a1 = area_km2(fixed) if fixed is not None else 0.0
                    pct = None if a0 == 0 else round((a1 - a0) / a0 * 100.0, 6)
                    row["repair"] = {**info, "repaired_valid": bool(fixed is not None and fixed.is_valid), "repaired_geometry_type": None if fixed is None else fixed.geom_type,
                                     "repaired_vertices": 0 if fixed is None else vertex_count(fixed), "area_original_km2": round(a0, 6), "area_repaired_km2": round(a1, 6),
                                     "area_change_pct": pct, "exceeds_max_area_change": pct is None or abs(pct) > max_area_change_pct}
        report_features.append(row)

    bounds = None
    if all_bounds:
        bounds = (min(b[0] for b in all_bounds), min(b[1] for b in all_bounds), max(b[2] for b in all_bounds), max(b[3] for b in all_bounds))
    crs = detect_crs(obj, bounds)

    def dupes(values):
        seen, out = {}, set()
        for v in values:
            if v is None:
                continue
            seen[v] = seen.get(v, 0) + 1
        return sorted(k for k, n in seen.items() if n > 1)

    names_norm = [r["name_resolution"]["normalized"] for r in report_features if r["name_resolution"] and r["name_resolution"]["normalized"]]
    resolved_codes = [r["name_resolution"]["code"] for r in report_features if r["name_resolution"] and r["name_resolution"]["code"]]
    wkb_hashes = []
    for g in geoms:
        wkb_hashes.append(None if g is None or g.is_empty else hashlib.sha256(shapely.to_wkb(shapely.normalize(g))).hexdigest())
    dup_geoms = [h[:16] for h in dupes(wkb_hashes)]
    dup_codes_in_file = dupes([str(r["code_in_file"]) for r in report_features if r["code_in_file"] is not None])
    unresolved = [r["index"] for r in report_features if r["name_resolution"] and not r["name_resolution"]["code"]]

    n_invalid = sum(1 for r in report_features if r["valid"] is False)
    n_empty = sum(1 for r in report_features if r["empty"] or r["null_geometry"] or r["unreadable"])
    big_repairs = [r["index"] for r in report_features if r["repair"] and r["repair"]["exceeds_max_area_change"]]
    unrepairable = [r["index"] for r in report_features if r["repair"] and not r["repair"]["repaired_valid"]]
    types: dict = {}
    for r in report_features:
        if r["geometry_type"]:
            types[r["geometry_type"]] = types.get(r["geometry_type"], 0) + 1

    checks = []

    def check(cid, ok, detail="", level="FAIL"):
        checks.append({"id": cid, "status": "PASS" if ok else level, "detail": detail})

    check("crs_supported", crs["supported"], crs["status"])
    check("crs_declared", crs["declared"] is not None or not require_declared_crs, "no crs member (WGS84 assumed)" if crs["declared"] is None else crs["status"],
          level="FAIL" if require_declared_crs else "WARN")
    check("no_empty_or_null_geometry", n_empty == 0, f"{n_empty} empty/null/unreadable feature(s)")
    check("all_geometries_valid", n_invalid == 0, f"{n_invalid} invalid feature(s); see 'repair' per feature", level="WARN")
    check("repairs_successful", not unrepairable, f"features whose repair is still invalid or empty: {unrepairable}")
    check("repair_area_change_within_limit", not big_repairs, f"features exceeding {max_area_change_pct}%: {big_repairs}")
    check("no_duplicate_geometries", not dup_geoms, f"{len(dup_geoms)} duplicated geometry group(s)")
    if name_prop:
        check("no_duplicate_names", not dupes(names_norm), f"duplicated normalised names: {dupes(names_norm)}")
        check("no_duplicate_resolved_codes", not dupes(resolved_codes), f"duplicated resolved codes: {dupes(resolved_codes)}")
        check("all_names_resolve_to_one_province", not unresolved, f"features with an ambiguous / unknown / invalid name: {unresolved}")
    if code_prop:
        check("no_duplicate_codes_in_file", not dup_codes_in_file, f"codes repeated in the file: {dup_codes_in_file} (the file's codes are reported, never trusted)", level="WARN")
    if expected_features is not None:
        check("feature_count", len(feats) == expected_features, f"{len(feats)} features, expected {expected_features}")
    ok = all(c["status"] != "FAIL" for c in checks)
    legacy = []
    if name_prop and code_prop:
        legacy = [{"index": r["index"], "name": r["name"], **province_codes.check_legacy_code(r["name"], r["code_in_file"])} for r in report_features
                  if r["code_in_file"] is not None and r["name_resolution"] and r["name_resolution"]["code"] and str(r["code_in_file"]).strip() != r["name_resolution"]["code"]]
    return {"report_version": REPORT_VERSION, "input": {"name": input_name, "sha256": input_sha256}, "result": "PASS" if ok else "FAIL",
            "parameters": {"name_prop": name_prop, "code_prop": code_prop, "max_area_change_pct": max_area_change_pct, "expected_features": expected_features,
                           "require_declared_crs": require_declared_crs},
            "counts": {"features": len(feats), "vertices": sum(r["vertices"] for r in report_features), "geometry_types": dict(sorted(types.items())),
                       "invalid": n_invalid, "empty_or_null": n_empty, "repaired": sum(1 for r in report_features if r["repair"])},
            "crs": crs, "coordinate_bounds_lonlat": None if bounds is None else [round(b, 6) for b in bounds],
            "duplicates": {"geometry_groups": len(dup_geoms), "names": dupes(names_norm), "resolved_codes": dupes(resolved_codes), "codes_in_file": dup_codes_in_file},
            "file_codes_that_disagree_with_the_mapping": legacy, "checks": checks, "features": report_features,
            "note": "the repair is reported separately; the original geometry is never replaced in this report. Area figures are equal-area km2 on the WGS84 authalic sphere."}


def render_report(report: dict) -> str:
    return json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def write_repaired_geojson(obj: dict, output_dir: Path, *, stem: str, source_path: Path) -> Path:
    """Write a copy of the dataset in which every INVALID polygonal feature is replaced by its repair, to `output_dir/<stem>.repaired.geojson`.
    Refuses: an output directory equal to the source's directory, an existing target, an unrepairable feature. Atomic (temp file + rename); no partial file is left on failure."""
    source_path, out_dir = Path(source_path).resolve(), Path(output_dir).resolve()
    if out_dir == source_path.parent or out_dir == source_path:
        raise InputError("the output directory must differ from the directory of the source file")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{stem}.repaired.geojson"
    if target.resolve() == source_path:
        raise InputError("refusing to overwrite the source")
    if target.exists():
        raise InputError(f"refusing to overwrite an existing file: {target.name}")
    new = {k: v for k, v in obj.items() if k != "features"}
    new_feats = []
    for i, f in enumerate(obj["features"]):
        g = shape(f["geometry"]) if f.get("geometry") else None
        nf = dict(f)
        if g is not None and not g.is_empty and not g.is_valid:
            fixed, _ = repair_geometry(g)
            if fixed is None or not fixed.is_valid:
                raise InputError(f"feature {i} cannot be repaired to a valid polygonal geometry")
            nf["geometry"] = mapping(fixed)
        new_feats.append(nf)
    new["features"] = new_feats
    tmp = target.with_name(target.name + ".partial")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(new, fh, sort_keys=True, ensure_ascii=False, allow_nan=False)
            fh.write("\n")
        os.replace(tmp, target)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return target
