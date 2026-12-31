"""Stratified geographic benchmark runner (pure; takes layers and parameters from the caller).

HONESTY RULES BUILT IN
 * Results of the SYNTHETIC and REAL_WORLD realms are never merged; each report states its realm and what it can claim.
 * REAL_WORLD cases have ground_truth UNKNOWN: their numbers are 'against the author's expectation', labelled so, not accuracy.
 * The headline is FALSE ASSIGNMENTS by type, not overall accuracy: false_indonesian (claims Indonesian land where another kind is expected), false_foreign,
   false_water, false_province (a province code assigned that differs from the expected one). ABSTAIN (COASTAL_AMBIGUOUS / UNKNOWN) is neither correct nor wrong and is counted apart.
 * Protocol: parameters are chosen on `development` cases and FROZEN (fingerprint); `evaluate_acceptance` refuses to run unless the fingerprint it is given
   equals the parameters it is asked to evaluate, and refuses development cases. A parameter set that changed after the freeze is rejected, so the acceptance
   set cannot be used to tune. (The code cannot prevent someone from re-freezing after looking; the docs say so.)
 * The cause of a non-consistent result is NEVER inferred: the case's `possible_miss_causes` are listed as POSSIBLE, with cause_status UNKNOWN."""
from __future__ import annotations

from typing import Optional, Sequence

from . import territory as T
from .benchmark_cases import CATEGORIES, BenchmarkCase
from .layers import LayerSet

BENCHMARK_VERSION = "geo-benchmark-p3.2a-1"

_CLAIM = {T.IN_PROVINCE: "IDN_LAND", T.IDN_LAND_NEAR_PROVINCE: "IDN_LAND", T.IDN_LAND_UNASSIGNED: "IDN_LAND", T.FOREIGN_LAND: "FOREIGN_LAND", T.WATER_UNSPECIFIED: "WATER"}


class BenchmarkProtocolError(RuntimeError):
    pass


def judge(case: BenchmarkCase, result: T.Classification) -> dict:
    claimed = _CLAIM.get(result.territory_class)
    out = {"claimed_kind": claimed, "false_province": False}
    if case.expected_kind is None:
        out["outcome"] = "UNSCORED"
    elif case.expected_kind == "INVALID":
        out["outcome"] = "CONSISTENT" if result.territory_class == T.UNKNOWN and result.unknown_reason == "invalid_coordinates" else "FALSE_" + (claimed or "NON_UNKNOWN")
    elif result.territory_class in T.ABSTAIN_CLASSES:
        out["outcome"] = "ABSTAIN"
    elif claimed == case.expected_kind:
        out["outcome"] = "CONSISTENT"
    else:
        out["outcome"] = {"IDN_LAND": "FALSE_INDONESIAN", "FOREIGN_LAND": "FALSE_FOREIGN", "WATER": "FALSE_WATER"}[claimed]
    if result.province_code is not None and case.expected_province_code is not None and result.province_code != case.expected_province_code:
        out["false_province"] = True
    if result.province_code is not None and case.expected_kind in ("FOREIGN_LAND", "WATER", "INVALID"):
        out["false_province"] = True
    if case.expected_kind == "IDN_LAND" and case.expected_province_code and result.territory_class == T.IDN_LAND_NEAR_PROVINCE:
        out["nearest_matches_expected_province"] = result.nearest_province_code == case.expected_province_code
    return out


def _empty_row() -> dict:
    return {"n": 0, "consistent": 0, "abstain": 0, "false_indonesian": 0, "false_foreign": 0, "false_water": 0, "false_other": 0, "false_province": 0, "unscored": 0}


def _tally(row: dict, outcome: str, false_province: bool) -> None:
    row["n"] += 1
    key = {"CONSISTENT": "consistent", "ABSTAIN": "abstain", "UNSCORED": "unscored", "FALSE_INDONESIAN": "false_indonesian", "FALSE_FOREIGN": "false_foreign", "FALSE_WATER": "false_water"}.get(outcome, "false_other")
    row[key] += 1
    if false_province:
        row["false_province"] += 1


def evaluate(cases: Sequence[BenchmarkCase], layers: LayerSet, params: T.Parameters, *, expected_layer_versions=None) -> dict:
    realms = sorted({c.realm for c in cases})
    splits = sorted({c.split for c in cases})
    if len(realms) > 1:
        raise BenchmarkProtocolError("synthetic and real-world cases must not be evaluated in one report")
    by_cat = {c: _empty_row() for c in CATEGORIES}
    total = _empty_row()
    rows, false_ids = [], []
    for c in cases:
        r = T.classify_point(c.lat, c.lon, layers, params, expected_layer_versions=expected_layer_versions)
        j = judge(c, r)
        _tally(by_cat[c.category], j["outcome"], j["false_province"])
        _tally(total, j["outcome"], j["false_province"])
        bad = j["outcome"].startswith("FALSE_") or j["false_province"]
        if bad:
            false_ids.append(c.case_id)
        rows.append({"case_id": c.case_id, "name": c.name, "category": c.category, "split": c.split, "coordinate_status": c.coordinate_status,
                     "class": r.territory_class, "precedence_step": r.precedence_step, "province_code": r.province_code, "nearest_province_code": r.nearest_province_code,
                     "nearest_province_distance_m": r.nearest_province_distance_m, "country_code": r.country_code, "flags": list(r.flags),
                     "ambiguity_reason": r.ambiguity_reason, "unknown_reason": r.unknown_reason, **j,
                     "possible_miss_causes": list(c.possible_miss_causes) if j["outcome"] not in ("CONSISTENT", "UNSCORED") else [],
                     "cause_status": "UNKNOWN" if j["outcome"] not in ("CONSISTENT", "UNSCORED") else "NOT_APPLICABLE"})
    claims = ("SYNTHETIC: validates the machinery on an invented geography; says nothing about real-world accuracy." if realms == ["SYNTHETIC"] else
              "REAL_WORLD, ground_truth UNKNOWN for every case: numbers are against the AUTHOR'S EXPECTATION, not accuracy against an independent reference.")
    empty_cats = [c for c in CATEGORIES if by_cat[c]["n"] == 0]
    return {"benchmark_version": BENCHMARK_VERSION, "rules_version": T.RULES_VERSION, "realm": realms[0] if realms else None, "splits": splits, "claims": claims,
            "layer_set_version": layers.version_with(params.fingerprint()), "layers": layers.provenance(), "parameters": params.as_dict(), "parameters_fingerprint": params.fingerprint(),
            "totals": total, "by_category": by_cat, "categories_without_cases": empty_cats, "false_assignment_case_ids": false_ids, "cases": rows}


def evaluate_development(cases, layers, params, **kw) -> dict:
    if any(c.split != "development" for c in cases):
        raise BenchmarkProtocolError("evaluate_development accepts development cases only")
    rep = evaluate(cases, layers, params, **kw)
    rep["freeze_fingerprint_to_use_for_acceptance"] = params.fingerprint()
    return rep


def evaluate_acceptance(cases, layers, params, *, frozen_fingerprint: Optional[str], **kw) -> dict:
    if not frozen_fingerprint:
        raise BenchmarkProtocolError("acceptance evaluation requires the fingerprint of the parameters frozen on the development set")
    if any(c.split != "acceptance" for c in cases):
        raise BenchmarkProtocolError("evaluate_acceptance accepts acceptance cases only")
    if params.fingerprint() != frozen_fingerprint:
        raise BenchmarkProtocolError("parameters differ from the frozen set: the acceptance set must not be used to tune")
    rep = evaluate(cases, layers, params, **kw)
    rep["frozen_fingerprint"] = frozen_fingerprint
    return rep
