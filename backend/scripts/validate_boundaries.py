"""Qualify a boundary GeoJSON before trusting province numbers.
    python -m scripts.validate_boundaries [path] [--name-prop PROVINSI] [--snap-km 0] [--expected-features 38] [--min-correct 38]
Exit code: 0 = PASS, 1 = file is readable but FAILS the criteria (see app/qualification.py), 2 = file invalid/unreadable.
A file that matches nothing never passes."""
from __future__ import annotations

import argparse
import sys

from app.boundaries import Boundaries, BoundaryError
from app.config import BACKEND_DIR
from app.qualification import DEFAULT_MIN_CORRECT, qualify


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default=str(BACKEND_DIR / "data/boundaries/indonesia-38-provinces.geojson"))
    ap.add_argument("--name-prop", default="PROVINSI")
    ap.add_argument("--snap-km", type=float, default=0.0)
    ap.add_argument("--expected-features", type=int, default=38)
    ap.add_argument("--min-correct", type=int, default=DEFAULT_MIN_CORRECT)
    a = ap.parse_args(argv)
    try:
        b = Boundaries.from_file(a.path, a.name_prop, a.snap_km)
    except (BoundaryError, OSError) as exc:
        print(f"INVALID: {exc}\nRESULT: FAIL (file could not be loaded)")
        return 2
    q = qualify(b, a.expected_features, a.min_correct)
    s = q.stats
    print(f"{s['features']} features | {s['vertices']} vertices | {s['repaired']} repaired in memory | version {b.version}")
    print(f"control points: {s['correct']} correct, {s['wrong']} WRONG, {s['unmatched_coastal']} coastal unmatched, "
          f"{s['unmatched_other']} other unmatched (of {s['control_points']}); open-sea matched to land: {s['sea_matched']} of {s['sea_points']}")
    if q.passed:
        print("RESULT: PASS")
        return 0
    print("RESULT: FAIL")
    for f in q.failures:
        print(f"  - {f}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
