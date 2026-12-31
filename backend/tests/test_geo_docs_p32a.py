"""P3.2a documentation guards. ORIGIN: added in P3.2a. HERMETIC: they only read shipped documents (skipped when docs/ is not shipped).
They cannot prove a document TRUE; they pin the commitments the documents make (no code claimed primary-verified, no tolerance adopted, real-world ground truth UNKNOWN,
tables equal to the code they describe) so that an edit cannot quietly drop them."""
import re
from pathlib import Path

import pytest

from geo import benchmark_cases, province_codes, synthetic, territory

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"


def doc(name):
    p = DOCS / name
    if not p.exists():
        pytest.skip(f"docs/{name} not shipped in this archive")
    return p.read_text(encoding="utf-8")


def test_the_province_mapping_document_table_equals_the_module_and_claims_no_primary_verification():
    t = doc("PROVINCE_CODE_MAPPING.md")
    for r in province_codes.mapping_table():
        assert f"| {r['code']} | {r['official_name']} | {r['island_group']} | SECONDARY |" in t, r["code"]
    assert t.count("| SECONDARY |") == 38 and "PRIMARY_VERIFIED" not in re.sub(r"`PRIMARY_VERIFIED`", "", t).replace("none is `PRIMARY_VERIFIED`", "")
    assert "must not be described as officially verified" in t and "Primary documents: not read" in t
    assert "## 4. What still has to be verified against the primary text" in t and "UNKNOWN" in t
    for ambiguous in ("nusa tenggara", "kalimantan", "irian jaya"):
        assert f"`{ambiguous}`" in t


def test_the_implementation_document_lists_the_seven_classes_the_seven_steps_and_adopts_no_tolerance():
    t = doc("TERRITORIAL_CLASSIFICATION_IMPLEMENTATION.md")
    for c in territory.CLASSES:
        assert c in t, c
    assert [int(n) for n in re.findall(r"^\| S(\d) \|", t, re.M)] == [1, 2, 3, 4, 5, 6, 7]
    assert "The 3 km figure of the P3.1 design is not in the engine" in t and "NOT DECIDED" in t and "**none**" in t
    assert "No province by tolerance" in t and "Not wired into anything" in t.replace("**Not wired into anything:**", "Not wired into anything")
    assert "does not read or write observations" in t and "NOT VERIFIED" in t
    for step_reason in ("layer_unavailable", "layer_version_mismatch", "land_layer_overlap", "border_disagreement", "shoreline_tolerance_unset", "province_tie"):
        assert step_reason in t


def test_the_benchmark_document_keeps_real_world_ground_truth_unknown_and_makes_no_accuracy_claim():
    t = doc("GEOGRAPHIC_BENCHMARK.md")
    assert "does not claim real-world geographic accuracy" in t and "never been run" in t and "`UNKNOWN` for every case" in t
    assert "no accuracy statement of any kind can be made" in t and "not an overall accuracy" in t
    assert synthetic.PROVENANCE is not None and territory.Parameters(**synthetic.TEST_ONLY_PARAMETERS).fingerprint() in t
    for c in benchmark_cases.real_world_cases():
        assert f"| {c.case_id} |" in t and c.coordinate_status in t
    assert "ESTIMATED" in t and "There is no real-world acceptance set" in t and "`provincial_border`" in t
    assert "The 3 km candidate was not adopted" in t


def test_the_geometry_document_states_exit_codes_read_only_and_the_conversion_gap():
    t = doc("GEOMETRY_VALIDATION.md")
    assert "Read-only on the source" in t and re.search(r"\| 0 \|.*\n\| 1 \|.*\n\| 2 \|", t)
    assert "Not implemented" in t and "shapefile" in t and "not an adopted production threshold" in t and "No boundary dataset is bundled or downloaded" in t


def test_the_readme_indexes_the_four_new_documents_and_states_the_scope():
    p = ROOT / "README.md"
    if not p.exists():
        pytest.skip("README not shipped")
    t = p.read_text(encoding="utf-8")
    for d in ("PROVINCE_CODE_MAPPING.md", "GEOMETRY_VALIDATION.md", "GEOGRAPHIC_BENCHMARK.md", "TERRITORIAL_CLASSIFICATION_IMPLEMENTATION.md"):
        assert f"docs/{d}" in t, d
    assert "P3.2a" in t
