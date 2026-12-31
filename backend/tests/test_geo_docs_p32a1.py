"""P3.2a.1 documentation guards. They cannot prove a document TRUE; they pin the commitments (no pass claimed, no tolerance adopted, ground truth UNKNOWN, sources and hashes recorded,
open decisions left open, numbers equal to the shipped result reports) so an edit cannot quietly drop them. HERMETIC: only reads shipped files (skipped when docs/ is not shipped)."""
import hashlib
import json
import re
from pathlib import Path

import pytest

from geo import real_world_sets as rws
from tests.test_geo_real_world_sets import FROZEN_ACC_SHA256, FROZEN_DEV_SHA256, FROZEN_FILE_SHA256

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"
RES = DOCS / "results"
GRID_SHA = "4cd0362d3d5f767546fb4d5a82e249e6fa8c1770e1fc3e92e5ec695e71049e68"


def doc(name):
    p = DOCS / name
    if not p.exists():
        pytest.skip(f"docs/{name} not shipped")
    return p.read_text(encoding="utf-8")


def res(name):
    p = RES / name
    if not p.exists():
        pytest.skip(f"docs/results/{name} not shipped")
    return p


def test_the_four_documents_exist_and_the_readme_indexes_them():
    names = ("REAL_WORLD_GEOGRAPHIC_BENCHMARK.md", "GEOGRAPHIC_DATA_PROVENANCE.md", "GEOGRAPHIC_BENCHMARK_RESULTS.md", "GEOGRAPHIC_BENCHMARK_LIMITATIONS.md")
    for n in names:
        doc(n)
    p = ROOT / "README.md"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        assert all(f"docs/{n}" in t for n in names) and "P3.2a.1" in t


def test_the_benchmark_document_records_the_freeze_the_grid_and_the_protocol():
    t = doc("REAL_WORLD_GEOGRAPHIC_BENCHMARK.md")
    for h in (FROZEN_FILE_SHA256, FROZEN_DEV_SHA256, FROZEN_ACC_SHA256, GRID_SHA):
        assert h in t
    assert "No pass is claimed" in t and "not independent enough" in t.lower().replace("is not independent enough", "not independent enough") and "no tolerance was adopted" in t
    assert "refuses (exit 2)" in t and "procedural" in t and "no change" in t.lower()
    for kind in ("SECONDARY_ATTRIBUTE", "MARGIN_BASED", "SELF_REFERENCE", "UNSCORED_STRESS", "AUTHOR_EXPECTATION_GROUND_TRUTH_UNKNOWN", "BY_DEFINITION"):
        assert kind in t
    assert "742 cases" in t and len(rws.ROWS) == 742


def test_the_provenance_document_records_licence_version_url_date_and_the_hashes_that_were_measured():
    t = doc("GEOGRAPHIC_DATA_PROVENANCE.md")
    fz = json.loads(res("geo_eval_p32a1_freeze.json").read_text())
    for rel, h in fz["input_sha256"].items():
        if len(h) == 64:
            assert h in t, rel
    assert "9b8e3de09048ef00dfc70357dbb9fa324493f214b5e0ae4daf1aa79a8d10116b" in t
    for needle in ("public domain", "OFFICIAL", "naturalearthdata.com", "5.1.1", "5.1.2", "2026-11-02", "NOT AVAILABLE", "UNKNOWN", "97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027",
                   "9380cca83db5f9aef52d5e762765100745f84b27", "proves neither the producer nor the licence"):
        assert needle.lower() in t.lower(), needle
    assert "No dataset is in the release ZIP" in t and "NOT VERIFIED" in t


def test_the_results_document_quotes_the_shipped_reports_and_claims_neither_accuracy_nor_a_pass():
    t = doc("GEOGRAPHIC_BENCHMARK_RESULTS.md")
    for name in ("geo_eval_p32a1_development_results.json", "geo_eval_p32a1_acceptance_results.json"):
        assert hashlib.sha256(res(name).read_bytes()).hexdigest() in t, name
    assert "do not show real-world accuracy" in t and "not a pass" in t and "no tolerance is adopted" in t and "does NOT show" in t.replace("do NOT show", "does NOT show")
    assert "**No pass.**" in t and "Nothing here chooses a value" in t


def test_the_numbers_in_the_results_document_match_the_shipped_reports():
    t = doc("GEOGRAPHIC_BENCHMARK_RESULTS.md")
    dev = json.loads(res("geo_eval_p32a1_development_results.json").read_text())
    acc = json.loads(res("geo_eval_p32a1_acceptance_results.json").read_text())
    assert dev["grid_sha256"] == acc["grid_sha256"] == GRID_SHA and (dev["n_cases"], acc["n_cases"]) == (426, 339) and dev["split"] == "development" and acc["split"] == "acceptance"
    key = "A_legacy38+NE10|C2_p31_candidate_3km"
    for rep in (dev, acc):
        for ind in ("indep:SECONDARY_ATTRIBUTE", "indep:MARGIN_BASED"):
            b = rep["runs"][key][ind]
            assert b["false_indonesian"] == 0 and b["false_foreign"] == 0 and b["false_water"] == 0
    for rep in (dev, acc):                                   # the table rows of the document are produced from these reports: spot-check the layer-set A / C2 row
        b1, b2 = rep["runs"][key]["indep:SECONDARY_ATTRIBUTE"], rep["runs"][key]["indep:MARGIN_BASED"]
        row = f"| A_legacy38+NE10 / C2_p31_candidate_3km | {b1['n_scored'] + b2['n_scored']} | {b1['consistent'] + b2['consistent']} |"
        assert row in t, row
    assert re.search(r"\| C_legacy38\+NE50 / C1_1km \| 142 \| 139 \| 2 \| 0 \| 0 \| 1 \|", t)


def test_the_limitations_document_keeps_every_decision_open_and_lists_what_is_not_available():
    t = doc("GEOGRAPHIC_BENCHMARK_LIMITATIONS.md")
    assert "Nothing below is decided" in t and "the decisions are yours" in t and "NOT AVAILABLE" in t
    rows = [l for l in t.splitlines() if re.match(r"^\| \d+ \| ", l)]
    assert len(rows) == 8
    for needle in ("Production tolerance", "assigned by proximity", "Natural Earth sufficient", "legacy boundary file fit", "maritime classification", "database migration"):
        assert needle.lower() in t.lower(), needle
    assert "not independent enough to declare a pass" in t and "No pass is claimed" in t and "Bekasi" in t and "adopt nothing yet" in t
    assert "independent point set with administrative parent" in t
