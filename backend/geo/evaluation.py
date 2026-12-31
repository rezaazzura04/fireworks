"""Pure evaluation maths for the real-world benchmark (P3.2a.1): judging, confusion matrix, precision / recall, coverage, abstention, false assignments.
No data is read here and the engine's output is NEVER used as ground truth: truth comes from the case (`truth_kind`, `expected_provinces`), the prediction from the engine.

EVALUATION RULES (stated, because 'unknown' must be neither right nor wrong by accident):
 * Scored cases are those with a `truth_kind` in {IDN_LAND, FOREIGN_LAND, WATER, INVALID}. Cases with truth_kind None (UNSCORED_STRESS) are NEVER scored: only their class distribution
   and their disagreement between configurations are reported.
 * A predicted class CLAIMS a kind: IN_PROVINCE / IDN_LAND_NEAR_PROVINCE / IDN_LAND_UNASSIGNED -> IDN_LAND; FOREIGN_LAND -> FOREIGN_LAND; WATER_UNSPECIFIED -> WATER.
   COASTAL_AMBIGUOUS and UNKNOWN ABSTAIN (no claim).
 * Outcome: CONSISTENT (claim equals truth), ABSTAIN, or a FALSE_* outcome: FALSE_INDONESIAN (claims IDN_LAND where truth is FOREIGN_LAND, WATER or INVALID), FALSE_FOREIGN (claims
   FOREIGN_LAND where truth is IDN_LAND), FALSE_WATER (claims WATER where truth is land), FALSE_OTHER (INVALID truth but a claim). INVALID truth is CONSISTENT only for UNKNOWN(invalid_coordinates).
 * FALSE PROVINCE: a province code was assigned (only IN_PROVINCE assigns one) and it is not in the case's `expected_provinces` set (a SET, because several provinces were split after the data vintage),
   or a province was assigned where the truth is not Indonesian land. A case with an empty expected set is not scored for province.
 * Coverage = (cases with a claim) / (scored cases). Abstention rate = 1 - coverage. Recall counts an abstention as a miss ('recall'); 'conditional recall' excludes abstentions.
   Precision = consistent claims of a kind / all claims of that kind (undefined, None, when there are no claims)."""
from __future__ import annotations

from typing import Iterable, Sequence

from . import territory as T

KINDS = ("IDN_LAND", "FOREIGN_LAND", "WATER")
TRUTH_KINDS = KINDS + ("INVALID",)
CLAIM = {T.IN_PROVINCE: "IDN_LAND", T.IDN_LAND_NEAR_PROVINCE: "IDN_LAND", T.IDN_LAND_UNASSIGNED: "IDN_LAND", T.FOREIGN_LAND: "FOREIGN_LAND", T.WATER_UNSPECIFIED: "WATER"}


def judge(truth_kind, expected_provinces: Sequence[str], result: T.Classification) -> dict:
    """Outcome of one prediction against one truth. Returns {'outcome', 'claimed', 'false_province', 'province_scored', 'province_correct'}."""
    claimed = CLAIM.get(result.territory_class)
    out = {"claimed": claimed, "false_province": False, "province_scored": False, "province_correct": False}
    if truth_kind is None:
        out["outcome"] = "UNSCORED"
        return out
    if truth_kind == "INVALID":
        out["outcome"] = "CONSISTENT" if (result.territory_class == T.UNKNOWN and result.unknown_reason == "invalid_coordinates") else "FALSE_OTHER"
        return out
    if claimed is None:
        out["outcome"] = "ABSTAIN"
    elif claimed == truth_kind:
        out["outcome"] = "CONSISTENT"
    elif claimed == "IDN_LAND":
        out["outcome"] = "FALSE_INDONESIAN"
    elif claimed == "FOREIGN_LAND":
        out["outcome"] = "FALSE_FOREIGN"
    else:
        out["outcome"] = "FALSE_WATER"
    if result.province_code is not None:
        if truth_kind != "IDN_LAND":
            out["false_province"] = True
        elif expected_provinces:
            out["province_scored"] = True
            out["province_correct"] = result.province_code in expected_provinces
            out["false_province"] = not out["province_correct"]
    return out


def confusion(rows: Iterable[dict]) -> dict:
    """{truth_kind: {class: count}} over scored rows (rows need 'truth_kind' and 'class')."""
    m = {t: {c: 0 for c in T.CLASSES} for t in TRUTH_KINDS}
    for r in rows:
        if r["truth_kind"] in m:
            m[r["truth_kind"]][r["class"]] += 1
    return m


def _div(a, b):
    return None if b == 0 else round(a / b, 4)


def summarise(rows: Sequence[dict]) -> dict:
    """rows: dicts with truth_kind, class, outcome, claimed, false_province, province_scored, province_correct. Returns the metric block used in the reports."""
    scored = [r for r in rows if r["truth_kind"] is not None]
    unscored = [r for r in rows if r["truth_kind"] is None]
    n = len(scored)
    cnt = lambda k: sum(1 for r in scored if r["outcome"] == k)
    claims = [r for r in scored if r["claimed"] is not None]
    out = {"n_cases": len(rows), "n_scored": n, "n_unscored": len(unscored), "consistent": cnt("CONSISTENT"), "abstain": cnt("ABSTAIN"),
           "ambiguous": sum(1 for r in scored if r["class"] == T.COASTAL_AMBIGUOUS), "unknown_class": sum(1 for r in scored if r["class"] == T.UNKNOWN),
           "false_indonesian": cnt("FALSE_INDONESIAN"), "false_foreign": cnt("FALSE_FOREIGN"), "false_water": cnt("FALSE_WATER"), "false_other": cnt("FALSE_OTHER"),
           "false_assignment_total": sum(1 for r in scored if r["outcome"].startswith("FALSE_")),
           "false_province": sum(1 for r in scored if r["false_province"]), "province_scored": sum(1 for r in scored if r["province_scored"]),
           "province_correct": sum(1 for r in scored if r["province_correct"]),
           "coverage": _div(len(claims) + sum(1 for r in scored if r["truth_kind"] == "INVALID" and r["outcome"] == "CONSISTENT"), n),
           "abstention_rate": _div(cnt("ABSTAIN"), n), "false_assignment_rate_of_scored": _div(sum(1 for r in scored if r["outcome"].startswith("FALSE_")), n),
           "confusion": confusion(scored)}
    pr = {}
    for k in KINDS:
        truth_k = [r for r in scored if r["truth_kind"] == k]
        claimed_k = [r for r in scored if r["claimed"] == k]
        tp = sum(1 for r in claimed_k if r["truth_kind"] == k)
        answered = [r for r in truth_k if r["claimed"] is not None]
        pr[k] = {"truth_n": len(truth_k), "claims_n": len(claimed_k), "true_claims": tp, "precision": _div(tp, len(claimed_k)), "recall": _div(tp, len(truth_k)),
                 "conditional_recall": _div(tp, len(answered))}
    out["precision_recall"] = pr
    dist = {}
    for r in unscored:
        dist[r["class"]] = dist.get(r["class"], 0) + 1
    out["unscored_class_distribution"] = dict(sorted(dist.items()))
    return out


def claims_indonesia(cls: str) -> bool:
    return cls in T.INDONESIAN_CLASSES


def compare_runs(a: Sequence[dict], b: Sequence[dict]) -> dict:
    """Sensitivity: how many cases change class (or flip the Indonesian / non-Indonesian claim) between two runs over the SAME cases (matched by id). Not a measure of correctness."""
    bi = {r["id"]: r for r in b}
    pairs = [(r, bi[r["id"]]) for r in a if r["id"] in bi]
    changed = [(x, y) for x, y in pairs if x["class"] != y["class"]]
    flip = [(x, y) for x, y in pairs if claims_indonesia(x["class"]) != claims_indonesia(y["class"])]
    prov = [(x, y) for x, y in pairs if x.get("province_code") != y.get("province_code")]
    return {"n": len(pairs), "class_changed": len(changed), "class_changed_pct": _div(len(changed), len(pairs)), "indonesian_claim_flipped": len(flip),
            "province_code_changed": len(prov), "changed_ids_sample": [x["id"] for x, _ in changed[:8]],
            "transitions": _transitions(changed)}


def _transitions(changed) -> dict:
    t = {}
    for x, y in changed:
        k = f"{x['class']} -> {y['class']}"
        t[k] = t.get(k, 0) + 1
    return dict(sorted(t.items(), key=lambda kv: -kv[1])[:12])
