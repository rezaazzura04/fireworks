"""P3.2a.1 evaluation maths (geo/evaluation.py). SYNTHETIC rows with hand-computed expectations: judging rules, confusion matrix, precision / recall, coverage, abstention, unscored cases,
province SETS, and run-to-run comparison. No reference data, no engine run on real layers."""
import pytest

from geo import evaluation as ev, territory as T


def res(cls, *, province=None, reason=None, country=None):
    return T.Classification(territory_class=cls, precedence_step=4, reasons=("t",), lat=0.5, lon=110.3, province_code=province, attribution_method="polygon" if province else "none",
                            unknown_reason=reason, country_code=country)


def row(truth, cls, *, exp=(), province=None, reason=None, cid="x"):
    r = res(cls, province=province, reason=reason)
    j = ev.judge(truth, exp, r)
    return {"id": cid, "truth_kind": truth, "class": cls, "province_code": province, "category": "c", "independence": "i", **j}


@pytest.mark.parametrize("truth, cls, outcome", [
    ("IDN_LAND", T.IN_PROVINCE, "CONSISTENT"), ("IDN_LAND", T.IDN_LAND_NEAR_PROVINCE, "CONSISTENT"), ("IDN_LAND", T.IDN_LAND_UNASSIGNED, "CONSISTENT"),
    ("FOREIGN_LAND", T.FOREIGN_LAND, "CONSISTENT"), ("WATER", T.WATER_UNSPECIFIED, "CONSISTENT"),
    ("IDN_LAND", T.COASTAL_AMBIGUOUS, "ABSTAIN"), ("FOREIGN_LAND", T.UNKNOWN, "ABSTAIN"), ("WATER", T.COASTAL_AMBIGUOUS, "ABSTAIN"),
    ("FOREIGN_LAND", T.IN_PROVINCE, "FALSE_INDONESIAN"), ("FOREIGN_LAND", T.IDN_LAND_UNASSIGNED, "FALSE_INDONESIAN"), ("WATER", T.IDN_LAND_NEAR_PROVINCE, "FALSE_INDONESIAN"),
    ("IDN_LAND", T.FOREIGN_LAND, "FALSE_FOREIGN"), ("WATER", T.FOREIGN_LAND, "FALSE_FOREIGN"),
    ("IDN_LAND", T.WATER_UNSPECIFIED, "FALSE_WATER"), ("FOREIGN_LAND", T.WATER_UNSPECIFIED, "FALSE_WATER")])
def test_every_outcome_is_defined_by_the_stated_rules(truth, cls, outcome):
    assert ev.judge(truth, (), res(cls))["outcome"] == outcome


def test_invalid_truth_is_consistent_only_for_unknown_invalid_coordinates():
    assert ev.judge("INVALID", (), res(T.UNKNOWN, reason="invalid_coordinates"))["outcome"] == "CONSISTENT"
    assert ev.judge("INVALID", (), res(T.UNKNOWN, reason="layer_unavailable:L1"))["outcome"] == "FALSE_OTHER"
    assert ev.judge("INVALID", (), res(T.IN_PROVINCE, province="X"))["outcome"] == "FALSE_OTHER"


def test_unknown_truth_is_never_right_or_wrong():
    for cls in T.CLASSES:
        j = ev.judge(None, ("11",), res(cls, province="11" if cls == T.IN_PROVINCE else None))
        assert j["outcome"] == "UNSCORED" and j["false_province"] is False and j["province_scored"] is False


def test_province_is_judged_against_a_SET_of_codes_and_only_when_a_province_was_assigned():
    ok = ev.judge("IDN_LAND", ("91", "93", "94", "95"), res(T.IN_PROVINCE, province="93"))
    assert (ok["province_scored"], ok["province_correct"], ok["false_province"]) == (True, True, False)
    bad = ev.judge("IDN_LAND", ("31",), res(T.IN_PROVINCE, province="32"))
    assert (bad["province_scored"], bad["province_correct"], bad["false_province"], bad["outcome"]) == (True, False, True, "CONSISTENT")        # right kind, wrong province: counted apart
    none = ev.judge("IDN_LAND", ("31",), res(T.IDN_LAND_NEAR_PROVINCE))
    assert (none["province_scored"], none["false_province"]) == (False, False)                                                                  # nothing assigned: nothing to judge
    empty = ev.judge("IDN_LAND", (), res(T.IN_PROVINCE, province="32"))
    assert (empty["province_scored"], empty["false_province"]) == (False, False)                                                                # no expectation: not scored
    assert ev.judge("FOREIGN_LAND", (), res(T.IN_PROVINCE, province="32"))["false_province"] is True
    assert ev.judge("WATER", (), res(T.IN_PROVINCE, province="32"))["false_province"] is True


def test_confusion_precision_recall_coverage_abstention_by_hand():
    rows = [row("IDN_LAND", T.IN_PROVINCE, exp=("11",), province="11"), row("IDN_LAND", T.IN_PROVINCE, exp=("11",), province="12"), row("IDN_LAND", T.IDN_LAND_UNASSIGNED),
            row("IDN_LAND", T.COASTAL_AMBIGUOUS), row("IDN_LAND", T.FOREIGN_LAND),
            row("FOREIGN_LAND", T.FOREIGN_LAND), row("FOREIGN_LAND", T.IN_PROVINCE, province="11"), row("FOREIGN_LAND", T.UNKNOWN),
            row("WATER", T.WATER_UNSPECIFIED), row("WATER", T.WATER_UNSPECIFIED), row("WATER", T.COASTAL_AMBIGUOUS),
            row("INVALID", T.UNKNOWN, reason="invalid_coordinates"),
            row(None, T.FOREIGN_LAND), row(None, T.COASTAL_AMBIGUOUS)]
    s = ev.summarise(rows)
    assert (s["n_cases"], s["n_scored"], s["n_unscored"]) == (14, 12, 2)
    assert (s["consistent"], s["abstain"], s["ambiguous"], s["unknown_class"]) == (7, 3, 2, 2)          # abstain: IDN ambiguous, FOREIGN unknown, WATER ambiguous; unknown class also counts INVALID
    assert (s["false_indonesian"], s["false_foreign"], s["false_water"], s["false_other"], s["false_assignment_total"]) == (1, 1, 0, 0, 2)
    assert s["false_province"] == 2 and s["province_scored"] == 2 and s["province_correct"] == 1       # (11 ok, 12 wrong) + (province on a foreign point)
    assert s["abstention_rate"] == pytest.approx(3 / 12, abs=1e-4)
    claims = 12 - 3 - 1                                                                                 # scored cases with a claim: 8; the INVALID one is consistent without a claim
    assert s["coverage"] == pytest.approx((claims + 1) / 12, abs=1e-4)
    pr = s["precision_recall"]
    assert pr["IDN_LAND"] == {"truth_n": 5, "claims_n": 4, "true_claims": 3, "precision": 0.75, "recall": 0.6, "conditional_recall": 0.75}
    assert pr["FOREIGN_LAND"]["claims_n"] == 2 and pr["FOREIGN_LAND"]["true_claims"] == 1 and pr["FOREIGN_LAND"]["precision"] == 0.5 and pr["FOREIGN_LAND"]["recall"] == pytest.approx(0.3333, abs=1e-4)
    assert pr["WATER"] == {"truth_n": 3, "claims_n": 2, "true_claims": 2, "precision": 1.0, "recall": pytest.approx(0.6667, abs=1e-4), "conditional_recall": 1.0}
    cm = s["confusion"]
    assert cm["IDN_LAND"][T.IN_PROVINCE] == 2 and cm["IDN_LAND"][T.FOREIGN_LAND] == 1 and cm["INVALID"][T.UNKNOWN] == 1 and sum(sum(v.values()) for v in cm.values()) == 12
    assert s["unscored_class_distribution"] == {T.COASTAL_AMBIGUOUS: 1, T.FOREIGN_LAND: 1}


def test_precision_is_undefined_not_zero_when_there_are_no_claims():
    s = ev.summarise([row("IDN_LAND", T.COASTAL_AMBIGUOUS), row("WATER", T.UNKNOWN)])
    assert s["precision_recall"]["IDN_LAND"]["precision"] is None and s["precision_recall"]["IDN_LAND"]["recall"] == 0.0
    assert s["coverage"] == 0.0 and s["abstention_rate"] == 1.0
    assert ev.summarise([])["coverage"] is None


def test_engine_output_is_never_used_as_truth_the_summary_reads_the_case_only():
    a = row("FOREIGN_LAND", T.IN_PROVINCE, province="11")
    b = row("FOREIGN_LAND", T.FOREIGN_LAND)
    assert a["outcome"] == "FALSE_INDONESIAN" and b["outcome"] == "CONSISTENT"      # the same truth, judged on the prediction alone


def test_compare_runs_counts_class_changes_indonesian_flips_and_province_changes():
    a = [{"id": "1", "class": T.IN_PROVINCE, "province_code": "11"}, {"id": "2", "class": T.FOREIGN_LAND, "province_code": None}, {"id": "3", "class": T.WATER_UNSPECIFIED, "province_code": None}]
    b = [{"id": "1", "class": T.IN_PROVINCE, "province_code": "12"}, {"id": "2", "class": T.IDN_LAND_UNASSIGNED, "province_code": None}, {"id": "3", "class": T.WATER_UNSPECIFIED, "province_code": None},
         {"id": "4", "class": T.UNKNOWN, "province_code": None}]
    c = ev.compare_runs(a, b)
    assert (c["n"], c["class_changed"], c["indonesian_claim_flipped"], c["province_code_changed"]) == (3, 1, 1, 1) and c["transitions"] == {"FOREIGN_LAND -> IDN_LAND_UNASSIGNED": 1}
    assert ev.compare_runs(a, a)["class_changed"] == 0
