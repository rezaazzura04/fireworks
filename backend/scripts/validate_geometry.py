"""Validate a boundary dataset (GeoJSON) WITHOUT modifying it. P3.2a tooling; not used by the application.

    cd backend
    python -m scripts.validate_geometry PATH.geojson --name-prop PROVINSI [--code-prop KODE_PROV] [--expected-features 38]
                                                     [--max-area-change-pct 0.1] [--report OUT.json] [--repaired-output-dir DIR] [--require-declared-crs]

Exit codes: 0 every check passed (warnings allowed), 1 at least one check failed, 2 the input cannot be analysed (unreadable, not a FeatureCollection) or an output
path is unsafe. Reads the source read-only; writes only to --report / --repaired-output-dir, never to the source or its directory. No network, no database, no .env."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from geo import geometry_validation as gv


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("path", type=Path)
    ap.add_argument("--name-prop", default=None, help="property holding the province name (enables the name -> official-code checks)")
    ap.add_argument("--code-prop", default=None, help="property holding the file's own code; reported, never trusted")
    ap.add_argument("--expected-features", type=int, default=None)
    ap.add_argument("--max-area-change-pct", type=float, default=gv.DEFAULT_MAX_AREA_CHANGE_PCT, help="largest tolerated |area change| of a repair (default %(default)s, a candidate not an adopted value)")
    ap.add_argument("--require-declared-crs", action="store_true", help="fail when the file has no crs member (otherwise: warn and assume WGS84 lon/lat if the range fits)")
    ap.add_argument("--report", type=Path, default=None, help="write the JSON report here (never the source path)")
    ap.add_argument("--repaired-output-dir", type=Path, default=None, help="also write a repaired copy into this SEPARATE directory (never beside the source, never overwriting)")
    a = ap.parse_args(argv)
    try:
        src = a.path.resolve()
        if a.report is not None and a.report.resolve() == src:
            raise gv.InputError("--report must not be the source file")
        obj, sha = gv.load_geojson(src)
        rep = gv.analyze(obj, input_name=src.name, input_sha256=sha, name_prop=a.name_prop, code_prop=a.code_prop, max_area_change_pct=a.max_area_change_pct,
                         expected_features=a.expected_features, require_declared_crs=a.require_declared_crs)
        text = gv.render_report(rep)
        if a.report is not None:
            a.report.write_text(text, encoding="utf-8", newline="\n")
        if a.repaired_output_dir is not None:
            written = gv.write_repaired_geojson(obj, a.repaired_output_dir, stem=src.stem, source_path=src)
            print(f"repaired copy written: {written}")
    except gv.InputError as e:
        print(f"input error: {e}", file=sys.stderr)
        return gv.EXIT_BAD_INPUT
    c = rep["counts"]
    print(f"{rep['result']}: {c['features']} features, {c['vertices']} vertices, {c['invalid']} invalid, {c['repaired']} repaired; CRS {rep['crs']['status']}")
    for chk in rep["checks"]:
        if chk["status"] != "PASS":
            print(f"  [{chk['status']}] {chk['id']}: {chk['detail']}")
    if a.report is None:
        print(text)
    return gv.EXIT_OK if rep["result"] == "PASS" else gv.EXIT_CHECKS_FAILED


if __name__ == "__main__":
    sys.exit(main())
