"""Validate a CSV of INDEPENDENT evidence points before it may be used as geographic ground truth (P3.2a.2 evidence readiness). Offline; stdlib + geo.province_codes only; never writes next to its input.

    cd backend
    python -m scripts.validate_evidence_points POINTS.csv [--min-per-category 50] [--leakage-radius-m 1000] [--max-uncertainty-m N] [--report OUT.json] [--today YYYY-MM-DD]

The columns are those of docs/templates/independent_evidence_points_template.csv. This tool does NOT judge whether a place is where its source says; it refuses a file that cannot be
traced, is not independent of the layers under test, leaks between development and acceptance, or is too thin in a hard category. It accepts no point "because the place name matches".
Exit codes: 0 every check passed, 1 at least one check failed, 2 unreadable input / missing columns. The leakage radius and the per-category minimum are DATA-HYGIENE parameters (the minimum is
the owner's stated target of 50); none of them is a geographic tolerance and none is an engine parameter."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

from geo import province_codes

COLUMNS = ["point_id", "split", "category", "place_name", "latitude", "longitude", "coordinate_uncertainty_m", "coordinate_quality", "expected_country", "expected_admin_parent_code", "truth_class",
           "cluster_id", "coordinate_source_id", "coordinate_source_record", "coordinate_source_version", "truth_source_id", "truth_source_record", "truth_source_version", "retrieval_date",
           "licence_terms_id", "licence_status", "independence_class", "notes"]
REQUIRED = [c for c in COLUMNS if c not in ("place_name", "notes", "expected_admin_parent_code")]
SPLITS = ("development", "acceptance")
HARD_CATEGORIES = ("coastal", "small_island", "land_border", "provincial_border")
CATEGORIES = HARD_CATEGORIES + ("inland", "sea", "foreign_land")
QUALITY = ("SURVEYED", "OFFICIAL_REGISTER", "GAZETTEER_PRECISE", "APPROXIMATE")
TRUTH = ("IDN_LAND", "FOREIGN_LAND", "WATER")
LICENCE = ("CLEAR_REDISTRIBUTABLE", "CLEAR_INTERNAL_ONLY", "UNKNOWN")
INDEPENDENCE = ("INDEPENDENT_OF_LAYERS_UNDER_TEST", "SAME_PRODUCER_AS_LAYER", "SELF_REFERENCE", "UNKNOWN")
DISALLOWED_ACCEPTANCE_SOURCES = ("natural_earth", "naturalearth", "ne_10m", "ne_50m")      # the land layer under test: it may not also be the acceptance truth
EXIT_OK, EXIT_FAILED, EXIT_BAD_INPUT = 0, 1, 2


def hav_m(la1, lo1, la2, lo2) -> float:
    p1, p2 = math.radians(la1), math.radians(la2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def traceable(rec: str, place: str) -> bool:
    """A source record must be an identifier or URL that can be followed; a bare place name (or the place name again) is not a source."""
    rec = (rec or "").strip()
    if len(rec) < 4 or rec.lower() == (place or "").strip().lower():
        return False
    return bool(re.search(r"https?://|doi:|[A-Za-z]+[:/_-]?\d|\d{3,}", rec))


def validate(rows: list, *, min_per_category: int, leakage_radius_m: float, max_uncertainty_m, today: dt.date) -> dict:
    fails: list = []
    warns: list = []

    def fail(rule, pid, msg):
        fails.append({"rule": rule, "point_id": pid, "detail": msg})

    seen: dict = {}
    parsed = []
    for i, r in enumerate(rows, 2):                          # line numbers as in a spreadsheet (header = 1)
        pid = (r.get("point_id") or "").strip() or f"line{i}"
        for c in REQUIRED:
            if not (r.get(c) or "").strip():
                fail("required-field", pid, f"{c} is empty")
        if pid in seen:
            fail("duplicate-id", pid, f"also on line {seen[pid]}")
        seen[pid] = i
        if r.get("split") not in SPLITS:
            fail("enum", pid, f"split must be one of {SPLITS}")
        if r.get("category") not in CATEGORIES:
            fail("enum", pid, f"category must be one of {CATEGORIES}")
        for col, allowed in (("coordinate_quality", QUALITY), ("truth_class", TRUTH), ("licence_status", LICENCE), ("independence_class", INDEPENDENCE)):
            if r.get(col) not in allowed:
                fail("enum", pid, f"{col} must be one of {allowed}")
        try:
            la, lo = float(r["latitude"]), float(r["longitude"])
            if not (math.isfinite(la) and math.isfinite(lo) and -90 <= la <= 90 and -180 <= lo <= 180) or (la == 0 and lo == 0):
                raise ValueError
        except (KeyError, ValueError, TypeError):
            fail("coordinates", pid, "latitude / longitude missing, not numeric, out of range, or (0, 0)")
            la = lo = None
        try:
            unc = float(r.get("coordinate_uncertainty_m") or "")
            if not math.isfinite(unc) or unc < 0:
                raise ValueError
            if max_uncertainty_m is not None and unc > max_uncertainty_m and r.get("split") == "acceptance":
                fail("uncertainty", pid, f"{unc} m exceeds the stated maximum {max_uncertainty_m} m for acceptance")
        except ValueError:
            fail("uncertainty", pid, "coordinate_uncertainty_m must be a number >= 0")
        try:
            d = dt.date.fromisoformat((r.get("retrieval_date") or "").strip())
            if d > today:
                fail("retrieval-date", pid, "retrieval date is in the future")
        except ValueError:
            fail("retrieval-date", pid, "retrieval_date must be YYYY-MM-DD")
        for kind in ("coordinate", "truth"):
            if (r.get(f"{kind}_source_record") or "").strip() and not traceable(r.get(f"{kind}_source_record"), r.get("place_name", "")):
                fail("untraceable-source", pid, f"{kind}_source_record is not an identifier or URL that can be followed (a place name is not a source)")
        country = (r.get("expected_country") or "").strip()
        if country and not re.fullmatch(r"[A-Z]{3}", country):
            fail("country", pid, "expected_country must be an ISO 3166-1 alpha-3 code")
        parent = (r.get("expected_admin_parent_code") or "").strip()
        if r.get("truth_class") == "IDN_LAND":
            if country != "IDN":
                fail("country", pid, "truth_class IDN_LAND requires expected_country IDN")
            if parent not in province_codes.BY_CODE:
                fail("admin-parent", pid, "IDN_LAND needs expected_admin_parent_code = an official two-digit province code from the mapping (SECONDARY table)")
        elif parent:
            fail("admin-parent", pid, "only IDN_LAND points have an Indonesian province parent")
        if r.get("truth_class") == "FOREIGN_LAND" and country == "IDN":
            fail("country", pid, "FOREIGN_LAND cannot have expected_country IDN")
        if r.get("licence_status") == "UNKNOWN":
            fail("licence", pid, "licence / terms UNKNOWN: such a point cannot be used or shipped")
        elif r.get("licence_status") == "CLEAR_INTERNAL_ONLY":
            warns.append({"rule": "internal-only", "point_id": pid, "detail": "usable for evaluation, must NOT be bundled in a release"})
        if r.get("split") == "acceptance":
            if r.get("independence_class") != "INDEPENDENT_OF_LAYERS_UNDER_TEST":
                fail("independence", pid, "acceptance points must be INDEPENDENT_OF_LAYERS_UNDER_TEST")
            for kind in ("coordinate", "truth"):
                sid = (r.get(f"{kind}_source_id") or "").lower().replace(" ", "_").replace("-", "_")
                if any(bad in sid for bad in DISALLOWED_ACCEPTANCE_SOURCES):
                    fail("acceptance-source", pid, f"{kind}_source_id is Natural Earth, the land layer under test: it cannot also be acceptance truth")
        parsed.append((pid, r, la, lo))

    # ---- leakage between development and acceptance ----
    dev = [p for p in parsed if p[1].get("split") == "development"]
    acc = [p for p in parsed if p[1].get("split") == "acceptance"]
    for key, label in (("cluster_id", "cluster"), ("coordinate_source_record", "coordinate source record"), ("truth_source_record", "truth source record")):
        d_vals = defaultdict(list)
        for pid, r, *_ in dev:
            if (r.get(key) or "").strip():
                d_vals[r[key].strip().lower()].append(pid)
        for pid, r, *_ in acc:
            v = (r.get(key) or "").strip().lower()
            if v and v in d_vals:
                fail("leakage", pid, f"same {label} as development point(s) {d_vals[v][:3]}")
    for pid, r, la, lo in acc:
        if la is None:
            continue
        for qid, q, qla, qlo in dev:
            if qla is not None and hav_m(la, lo, qla, qlo) < leakage_radius_m:
                fail("leakage", pid, f"within {leakage_radius_m:g} m of development point {qid}")
                break
    # ---- thin categories ----
    counts: dict = {c: {s: 0 for s in SPLITS} for c in HARD_CATEGORIES}
    for pid, r, *_ in parsed:
        if r.get("category") in counts and r.get("split") in SPLITS and r.get("independence_class") == "INDEPENDENT_OF_LAYERS_UNDER_TEST" and r.get("licence_status") != "UNKNOWN":
            counts[r["category"]][r["split"]] += 1
    for c in HARD_CATEGORIES:
        if counts[c]["acceptance"] < min_per_category:
            fail("too-few-points", c, f"{counts[c]['acceptance']} independent acceptance points, at least {min_per_category} required")
    return {"result": "PASS" if not fails else "FAIL", "points": len(rows), "failures": fails, "warnings": warns, "independent_counts_by_hard_category": counts,
            "parameters": {"min_per_category": min_per_category, "leakage_radius_m": leakage_radius_m, "max_uncertainty_m": max_uncertainty_m}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("csv", type=Path)
    ap.add_argument("--min-per-category", type=int, default=50, help="independent ACCEPTANCE points required per hard category (the owner's stated target; default %(default)s)")
    ap.add_argument("--leakage-radius-m", type=float, default=1000.0, help="an acceptance point closer than this to a development point is leakage (a data-hygiene proposal; default %(default)s)")
    ap.add_argument("--max-uncertainty-m", type=float, default=None, help="optional ceiling on coordinate_uncertainty_m for acceptance points (no default: not decided)")
    ap.add_argument("--today", default=None, help="override today's date (testing)")
    ap.add_argument("--report", type=Path, default=None)
    a = ap.parse_args(argv)
    try:
        with open(a.csv, newline="", encoding="utf-8-sig") as fh:
            rd = csv.DictReader(fh)
            missing = [c for c in COLUMNS if c not in (rd.fieldnames or [])]
            if missing:
                print(f"input error: missing columns: {missing}", file=sys.stderr)
                return EXIT_BAD_INPUT
            rows = list(rd)
        today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
        if a.report is not None and a.report.resolve() == a.csv.resolve():
            print("input error: --report must not be the input file", file=sys.stderr)
            return EXIT_BAD_INPUT
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
        print(f"input error: {type(e).__name__}", file=sys.stderr)
        return EXIT_BAD_INPUT
    rep = validate(rows, min_per_category=a.min_per_category, leakage_radius_m=a.leakage_radius_m, max_uncertainty_m=a.max_uncertainty_m, today=today)
    text = json.dumps(rep, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    if a.report:
        a.report.write_text(text, encoding="utf-8", newline="\n")
    print(f"{rep['result']}: {rep['points']} points, {len(rep['failures'])} failure(s), {len(rep['warnings'])} warning(s)")
    for f in rep["failures"][:25]:
        print(f"  [{f['rule']}] {f['point_id']}: {f['detail']}")
    return EXIT_OK if rep["result"] == "PASS" else EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
