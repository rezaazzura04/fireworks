"""P3.2a.2 documentation guards: the decision register keeps every decision OPEN and owner-approved only by the owner, the acquisition plan keeps the owner's minimum target and the leakage rules,
the Windows handoff separates environments and claims nothing for Windows. They pin commitments; they cannot prove a document true. HERMETIC: only reads shipped files."""
import re
from pathlib import Path

import pytest

from scripts import validate_evidence_points as vep

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"


def doc(name):
    p = DOCS / name
    if not p.exists():
        pytest.skip(f"docs/{name} not shipped")
    return p.read_text(encoding="utf-8")


def test_the_decision_register_has_nine_decisions_all_open_and_none_approved():
    t = doc("P3_2A2_DECISION_REGISTER.md")
    heads = re.findall(r"^## (D\d+)\. ", t, re.M)
    assert heads == [f"D{i}" for i in range(1, 10)]
    statuses = re.findall(r"\*\*Status: (\w+)\*\*", t)
    assert len(statuses) == 10 and set(statuses) == {"OPEN"}                            # nine decisions + the proposed exit criteria
    assert len(re.findall(r"\*\*Owner approval[^*]*:\*\* _none_", t)) == 10
    assert "APPROVED" in t and "Only the project owner changes a status" in t
    rows = [l for l in t.splitlines() if re.match(r"^\| D\d \|", l)]
    assert len(rows) == 9 and all("| OPEN | not given |" in l for l in rows)
    for topic in ("Production tolerances", "Province assignment by proximity", "Natural Earth", "Legacy 38-province", "Maritime classification", "Water mask", "Database migration", "provincial-edge", "Byte verification"):
        assert topic.lower() in t.lower(), topic
    for needed in ("Evidence available", "Evidence missing", "Alternatives", "Risks", "recommendation"):
        assert t.lower().count(needed.lower()) >= 9, needed


def test_the_register_quotes_the_frozen_numbers_and_decides_nothing_itself():
    t = doc("P3_2A2_DECISION_REGISTER.md")
    for n in ("32c798ad0aa1fadf3cd1816015e49b50fb9fb8bbb5aee6bcc55e8d910206ff90", "14 of 14", "40,977 / 24,991", "29.8%", "13.6%", "2.77%", "97.2%", "69.6%"):
        assert n in t, n
    assert "not a decision and not a default" in t and "never decides anything" in t
    assert "not real-world error rates" in t
    assert not re.search(r"\*\*Status: (APPROVED|REJECTED|DEFERRED)\*\*", t)


def test_the_acquisition_plan_keeps_the_owners_target_the_schema_and_the_leakage_rules():
    t = doc("P3_2A2_EVIDENCE_ACQUISITION_PLAN.md")
    assert "at least 50 independent acceptance points in each hard category" in t.replace("**", "").lower()
    for hard in ("coastal", "small islands", "land borders", "provincial borders"):
        assert hard in t
    for col in vep.COLUMNS:            # composite rows in the plan list `x_source_id` / `_record` / `_version` and `licence_terms_id`, `licence_status`: accept the shared prefix
        prefix = col.rsplit("_", 1)[0] if col.endswith(("_record", "_version")) else col
        assert f"`{col}`" in t or f"`{prefix}_id`" in t, col
    for rule in ("Split by cluster", "Split by source record", "Distance buffer", "Never the layers under test", "Selection before engine output", "Freeze", "No tuning on acceptance"):
        assert rule in t, rule
    for src in ("BIG", "BPS", "Fine coastline", "Independent land / country", "gazetteer", "CDN", "NOT STARTED", "NOT VERIFIED", "never ships"):
        assert src.lower() in t.lower(), src
    assert "A point is never accepted because a place name matches" in t and "No download, no licence decision, no engine change" in t


def test_the_windows_handoff_has_the_clean_install_section_and_claims_nothing_for_windows():
    t = doc("WINDOWS_HANDOFF.md")
    sec = t[t.index("## A. Release acceptance"):t.index("## 0. Rotate")]
    for needle in ("py -3.14 -m scripts.clean_install_check --work-dir", "Get-FileHash", "Expand-Archive", "temporary database", "NOT VERIFIED", "Node 22.22.2", "Python 3.14.8", "never reads",
                   "colorama", "uvloop", "win32-x64"):
        assert needle in sec, needle
    assert re.search(r"\*\*Same machine, release P3\.2a\.4\*\* \| \*\*NOT VERIFIED until you send the report", sec)           # updated in P3.2a.4: results of P3.2a.2 and P3.2a.3 exist, P3.2a.4's does not
    assert "Windows 10 Pro 22H2" in sec and "1127 passed / 13 skipped / 1 failed" in sec
    assert "Nothing below has been run on Windows by the assistant" in sec
    assert "pip install -r requirements-dev.txt -c constraints.txt" in t


def test_the_readme_indexes_the_new_documents_and_keeps_the_brand_header():
    p = ROOT / "README.md"
    if not p.exists():
        pytest.skip("README not shipped")
    t = p.read_text(encoding="utf-8")
    assert t.startswith("# FireWorks\n### Indonesia Fire Intelligence\n**See the Heat. Understand the Risk.**")
    for d in ("P3_2A2_DECISION_REGISTER.md", "P3_2A2_EVIDENCE_ACQUISITION_PLAN.md", "WINDOWS_HANDOFF.md"):
        assert f"docs/{d}" in t
