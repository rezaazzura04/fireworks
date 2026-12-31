"""Run the stratified geographic benchmark (P3.2a tooling; not used by the application).

    python -m scripts.geo_benchmark --realm synthetic --split development --test-parameters
    python -m scripts.geo_benchmark --realm synthetic --split acceptance --test-parameters --frozen-fingerprint pf-...
    python -m scripts.geo_benchmark --realm real --split development --province-geojson P --name-prop PROVINSI --land-geojson L --country-prop ISO_A3
                                    --t-land-m N --t-coast-m N --t-border-m N --t-gap-m N [--report OUT.json]

No tolerance has a default: pass each explicitly (an omitted one stays UNSET, which makes the engine abstain, not guess), or pass --test-parameters for the SYNTHETIC
fixture only (values that are NOT adopted for anything real). The real-world realm needs layer files that this repository does not ship; without them it cannot run
(exit 2). Real-world cases have ground_truth UNKNOWN: the report says so. Exit codes: 0 ran and no false assignment, 1 ran and at least one false assignment, 2 cannot run."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from geo import benchmark as bm, synthetic
from geo.benchmark_cases import real_world_cases
from geo.geometry_validation import InputError, load_geojson
from geo.layers import LandLayer, LayerBuildError, LayerProvenance, LayerSet, ProvinceLayer
from geo.territory import Parameters


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--realm", choices=("synthetic", "real"), required=True)
    ap.add_argument("--split", choices=("development", "acceptance"), required=True)
    ap.add_argument("--test-parameters", action="store_true", help="synthetic realm only: use the test-only tolerances (NOT adopted values)")
    for n in ("t-land-m", "t-coast-m", "t-border-m", "t-gap-m"):
        ap.add_argument(f"--{n}", type=float, default=None)
    ap.add_argument("--frozen-fingerprint", default=None, help="acceptance split: fingerprint printed by the development run")
    ap.add_argument("--province-geojson", type=Path)
    ap.add_argument("--name-prop", default=None)
    ap.add_argument("--land-geojson", type=Path)
    ap.add_argument("--country-prop", default=None)
    ap.add_argument("--layer-licence-status", default="UNKNOWN", help="recorded in the provenance of the layers you supply")
    ap.add_argument("--report", type=Path, default=None)
    a = ap.parse_args(argv)
    try:
        if a.test_parameters and a.realm != "synthetic":
            raise InputError("--test-parameters is for the synthetic realm only")
        params = Parameters(**synthetic.TEST_ONLY_PARAMETERS) if a.test_parameters else Parameters(t_land_m=a.t_land_m, t_coast_m=a.t_coast_m, t_border_m=a.t_border_m, t_gap_m=a.t_gap_m)
        if a.realm == "synthetic":
            layers, cases = synthetic.layers(l3=True, l4=True), synthetic.cases()
        else:
            if not (a.province_geojson and a.land_geojson and a.name_prop and a.country_prop):
                raise InputError("the real-world realm needs --province-geojson, --name-prop, --land-geojson and --country-prop (this repository ships no boundary or land data)")
            prov = lambda role: LayerProvenance(source=f"user-supplied file for {role}", crs="EPSG:4326", datum="WGS84 (ASSUMED)", licence_status=a.layer_licence_status, origin="REAL")
            l1_obj, l1_sha = load_geojson(a.province_geojson)
            l2_obj, l2_sha = load_geojson(a.land_geojson)
            layers = LayerSet(l1=ProvinceLayer.from_geojson(l1_obj, label=a.province_geojson.stem, provenance=prov("L1"), name_prop=a.name_prop),
                              l2=LandLayer.from_geojson(l2_obj, label=a.land_geojson.stem, provenance=prov("L2"), country_prop=a.country_prop))
            cases = real_world_cases()
        cases = [c for c in cases if c.split == a.split]
        if not cases:
            raise InputError(f"no {a.realm} cases in the {a.split} split" + (" (there is no real-world acceptance set: it needs an independent reference, UNKNOWN)" if a.realm == "real" else ""))
        rep = bm.evaluate_development(cases, layers, params) if a.split == "development" else bm.evaluate_acceptance(cases, layers, params, frozen_fingerprint=a.frozen_fingerprint)
    except (InputError, LayerBuildError, bm.BenchmarkProtocolError, ValueError) as e:
        print(f"cannot run: {e}", file=sys.stderr)
        return 2
    text = json.dumps(rep, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False, default=str) + "\n"
    if a.report:
        a.report.write_text(text, encoding="utf-8", newline="\n")
    t = rep["totals"]
    print(f"{rep['realm']} / {a.split}: {t['n']} cases, consistent {t['consistent']}, abstain {t['abstain']}, false_indonesian {t['false_indonesian']}, false_foreign {t['false_foreign']}, "
          f"false_water {t['false_water']}, false_province {t['false_province']}  [{rep['claims']}]")
    if not a.report:
        print(text)
    return 1 if rep["false_assignment_case_ids"] else 0


if __name__ == "__main__":
    sys.exit(main())
