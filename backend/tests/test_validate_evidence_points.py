"""P3.2a.2 evidence-readiness validator (scripts/validate_evidence_points.py). SYNTHETIC points only (invented coordinates and placeholder sources): this proves the GATE works, it supplies no evidence.
HERMETIC: temporary CSV files."""
import csv
import json
from pathlib import Path

import pytest

from scripts import validate_evidence_points as vep

TODAY = "2026-11-04"
ROOT = Path(__file__).resolve().parent.parent.parent
PROVS = ["11", "12", "13", "14", "15", "16", "17", "18"]


def row(i, split, cat, **over):
    base = {"point_id": f"{split[:3]}-{cat}-{i:03d}", "split": split, "category": cat, "place_name": f"Place {i}", "latitude": f"{-8 + (i % 40) * 0.25:.4f}", "longitude": f"{100 + (i // 40) * 0.5 + (i % 40) * 0.25:.4f}",
            "coordinate_uncertainty_m": "30", "coordinate_quality": "SURVEYED", "expected_country": "IDN", "expected_admin_parent_code": PROVS[i % len(PROVS)], "truth_class": "IDN_LAND",
            "cluster_id": f"{split[:3]}-{cat}-cluster-{i}", "coordinate_source_id": "SYNTHETIC_REGISTER", "coordinate_source_record": f"https://example.invalid/{split}/{cat}/coord/{i}",
            "coordinate_source_version": "v1", "truth_source_id": "SYNTHETIC_ADMIN_TABLE", "truth_source_record": f"https://example.invalid/{split}/{cat}/truth/{i}", "truth_source_version": "v1",
            "retrieval_date": "2026-11-01", "licence_terms_id": "SYNTHETIC-TERMS-1", "licence_status": "CLEAR_INTERNAL_ONLY", "independence_class": "INDEPENDENT_OF_LAYERS_UNDER_TEST", "notes": ""}
    base.update(over)
    return base


def good_rows(acc_per=50, dev_per=3):
    out, k = [], 0
    for cat in vep.HARD_CATEGORIES:
        for i in range(dev_per):
            out.append(row(k, "development", cat, latitude=f"{-10 + k * 0.05:.4f}", longitude=f"{95 + k * 0.05:.4f}")); k += 1
        for i in range(acc_per):
            out.append(row(k, "acceptance", cat, latitude=f"{5 - k * 0.05:.4f}", longitude=f"{141 - k * 0.05:.4f}")); k += 1
    return out


def write(tmp_path, rows, name="p.csv", cols=None):
    p = tmp_path / name
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols or vep.COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return p


def run(rows, **kw):
    return vep.validate(rows, min_per_category=kw.pop("min_per_category", 50), leakage_radius_m=kw.pop("leakage_radius_m", 1000.0), max_uncertainty_m=kw.pop("max_uncertainty_m", None),
                        today=__import__("datetime").date.fromisoformat(TODAY))


def rules(rep):
    return {f["rule"] for f in rep["failures"]}


def test_a_complete_synthetic_set_passes_and_counts_are_reported_per_hard_category():
    rep = run(good_rows())
    assert rep["result"] == "PASS", rep["failures"][:3]
    assert {c: v["acceptance"] for c, v in rep["independent_counts_by_hard_category"].items()} == {c: 50 for c in vep.HARD_CATEGORIES}
    assert all(w["rule"] == "internal-only" for w in rep["warnings"]) and rep["warnings"]


@pytest.mark.parametrize("mutate, rule", [
    (lambda r: r.update(latitude=""), "required-field"), (lambda r: r.update(split="test"), "enum"), (lambda r: r.update(category="beach"), "enum"),
    (lambda r: r.update(truth_class="LAND"), "enum"), (lambda r: r.update(coordinate_quality="GOOD"), "enum"),
    (lambda r: r.update(latitude="0", longitude="0"), "coordinates"), (lambda r: r.update(latitude="95"), "coordinates"), (lambda r: r.update(longitude="abc"), "coordinates"),
    (lambda r: r.update(coordinate_uncertainty_m="-1"), "uncertainty"), (lambda r: r.update(coordinate_uncertainty_m=""), "required-field"),
    (lambda r: r.update(retrieval_date="2027-01-01"), "retrieval-date"), (lambda r: r.update(retrieval_date="1 Nov 2026"), "retrieval-date"),
    (lambda r: r.update(coordinate_source_record="Jayapura"), "untraceable-source"), (lambda r: r.update(truth_source_record="Place 3"), "untraceable-source"), (lambda r: r.update(truth_source_record="abc"), "untraceable-source"),
    (lambda r: r.update(expected_country="Indonesia"), "country"), (lambda r: r.update(expected_country="PNG"), "country"),
    (lambda r: r.update(expected_admin_parent_code=""), "admin-parent"), (lambda r: r.update(expected_admin_parent_code="99"), "admin-parent"),
    (lambda r: r.update(truth_class="FOREIGN_LAND", expected_country="PNG"), "admin-parent"), (lambda r: r.update(truth_class="FOREIGN_LAND", expected_admin_parent_code="", expected_country="IDN"), "country"),
    (lambda r: r.update(licence_status="UNKNOWN"), "licence"),
])
def test_each_rule_refuses_the_violating_point(mutate, rule):
    rows = good_rows()
    mutate(rows[5])
    assert rule in rules(run(rows)), rule


def test_a_place_name_match_alone_is_never_a_source():
    for rec in ("Dobo", "dobo (aru)", "the village of Dobo"):
        rows = good_rows()
        rows[4].update(place_name="Dobo", truth_source_record=rec)
        assert "untraceable-source" in rules(run(rows)), rec
    rows = good_rows()                                           # a name that LOOKS like an identifier is still refused when the "record" is just the place name again
    rows[6].update(place_name="Pulau 12345", truth_source_record="pulau 12345")
    assert "untraceable-source" in rules(run(rows))
    rows = good_rows()
    rows[4].update(truth_source_record="doi:10.1234/abcd", coordinate_source_record="GAZ:12345")
    assert "untraceable-source" not in rules(run(rows))


def test_duplicate_ids_are_refused():
    rows = good_rows()
    rows[9]["point_id"] = rows[8]["point_id"]
    assert "duplicate-id" in rules(run(rows))


@pytest.mark.parametrize("field, value", [("independence_class", "SAME_PRODUCER_AS_LAYER"), ("independence_class", "SELF_REFERENCE"), ("independence_class", "UNKNOWN"),
                                           ("truth_source_id", "Natural Earth 5.1.1"), ("coordinate_source_id", "NATURAL-EARTH-populated-places"), ("truth_source_id", "NE_10m_admin_0")])
def test_an_acceptance_point_must_be_independent_and_cannot_use_the_land_layer_under_test(field, value):
    rows = good_rows()
    acc = next(r for r in rows if r["split"] == "acceptance")
    acc[field] = value
    assert {"independence", "acceptance-source"} & rules(run(rows))


def test_development_points_may_be_less_independent_but_the_gate_counts_only_independent_ones():
    rows = good_rows()
    dev = next(r for r in rows if r["split"] == "development")
    dev["independence_class"] = "SAME_PRODUCER_AS_LAYER"
    dev["truth_source_id"] = "Natural Earth"
    assert run(rows)["result"] == "PASS"
    rows2 = good_rows()
    for r in rows2:
        if r["category"] == "coastal" and r["split"] == "acceptance":
            r["independence_class"] = "SAME_PRODUCER_AS_LAYER"
    rep = run(rows2)
    assert any(f["rule"] == "too-few-points" and f["point_id"] == "coastal" for f in rep["failures"]) and rep["independent_counts_by_hard_category"]["coastal"]["acceptance"] == 0


def test_leakage_between_development_and_acceptance_is_detected_by_cluster_source_and_distance():
    for key in ("cluster_id", "coordinate_source_record", "truth_source_record"):
        rows = good_rows()
        d = next(r for r in rows if r["split"] == "development")
        a = next(r for r in rows if r["split"] == "acceptance")
        a[key] = d[key].upper()                                  # case-insensitive
        rep = run(rows)
        assert "leakage" in rules(rep) and any(a["point_id"] == f["point_id"] for f in rep["failures"] if f["rule"] == "leakage"), key
    rows = good_rows()
    d = next(r for r in rows if r["split"] == "development")
    a = next(r for r in rows if r["split"] == "acceptance")
    a["latitude"], a["longitude"] = d["latitude"], f"{float(d['longitude']) + 0.005:.4f}"        # about 550 m away
    assert "leakage" in rules(run(rows))
    assert "leakage" not in rules(run(rows, leakage_radius_m=100.0))
    a["longitude"] = f"{float(d['longitude']) + 0.05:.4f}"                                       # about 5.5 km away
    assert "leakage" not in rules(run(rows))


def test_too_few_independent_points_in_a_hard_category_fail_with_the_counts():
    rep = run(good_rows(acc_per=49))
    assert [f["point_id"] for f in rep["failures"] if f["rule"] == "too-few-points"] == list(vep.HARD_CATEGORIES)
    assert run(good_rows(acc_per=49), min_per_category=49)["result"] == "PASS"
    assert run(good_rows(acc_per=0))["independent_counts_by_hard_category"]["small_island"] == {"development": 3, "acceptance": 0}


def test_an_optional_uncertainty_ceiling_applies_to_acceptance_only():
    rows = good_rows()
    rows[0]["coordinate_uncertainty_m"] = "900"                                                  # development
    rows[10]["coordinate_uncertainty_m"] = "900"                                                 # acceptance
    assert run(rows)["result"] == "PASS"
    rep = run(rows, max_uncertainty_m=250.0)
    assert [f["point_id"] for f in rep["failures"] if f["rule"] == "uncertainty"] == [rows[10]["point_id"]]


def test_cli_exit_codes_report_and_the_input_is_never_overwritten(tmp_path, capsys):
    good = write(tmp_path, good_rows())
    out = tmp_path / "rep.json"
    assert vep.main([str(good), "--today", TODAY, "--report", str(out)]) == 0 and json.loads(out.read_text())["result"] == "PASS"
    bad_rows = good_rows()
    bad_rows[3]["licence_status"] = "UNKNOWN"
    bad = write(tmp_path, bad_rows, "bad.csv")
    assert vep.main([str(bad), "--today", TODAY]) == 1 and "[licence]" in capsys.readouterr().out
    before = good.read_bytes()
    assert vep.main([str(good), "--today", TODAY, "--report", str(good)]) == 2 and good.read_bytes() == before
    short = write(tmp_path, good_rows(), "short.csv", cols=[c for c in vep.COLUMNS if c != "licence_status"])
    assert vep.main([str(short), "--today", TODAY]) == 2
    assert vep.main([str(tmp_path / "missing.csv")]) == 2
    assert vep.main([str(good), "--today", "not-a-date"]) == 2


def test_the_template_has_exactly_the_validators_columns_and_no_data():
    t = ROOT / "docs" / "templates" / "independent_evidence_points_template.csv"
    if not t.exists():
        pytest.skip("docs not shipped")
    lines = t.read_text(encoding="utf-8").splitlines()
    assert lines == [",".join(vep.COLUMNS)]


def test_the_gate_uses_only_the_standard_library_and_the_province_mapping():
    import ast
    tree = ast.parse(Path(vep.__file__).read_text(encoding="utf-8"))
    roots = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert roots <= {"__future__", "argparse", "csv", "datetime", "json", "math", "re", "sys", "collections", "pathlib", "geo"}
