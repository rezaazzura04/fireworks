"""P3.2a.2 guard: the P3.2a.1 results stay intact. (tests/test_geo_independence.py is NOT pinned: P3.2a.2 deliberately added scripts/validate_evidence_points.py to its allow-list of scripts that may import geo.) Pins (SHA-256) the geographic engine (backend/geo), the frozen benchmark cases, the development / acceptance results and the freeze record
(docs/results), the P3.2a.1 and earlier geographic documents, the geo scripts and tests, the migrations and every backend/app file EXCEPT the two files rebranded in P3.2a.2 (app/main.py: API title,
app/exporter.py: CSV metadata line). A later change to any pinned file must be deliberate: a new phase replaces the pin file in the same change, with an erratum / changelog entry for historical documents.
REPLACES tests/test_geo_core_unchanged.py (P3.2a.1), whose pin also covered the frontend and the release builder, both intentionally changed in P3.2a.2 (branding; release hygiene).
HERMETIC: reads shipped files only."""
import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
PIN = Path(__file__).resolve().parent / "pins" / "frozen_p32a1_files.txt"
REBRANDED = {"backend/app/main.py", "backend/app/exporter.py"}


def pinned():
    out = {}
    for line in PIN.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, p = line.split("  ", 1)
            out[p] = h
    return out


def test_the_pin_covers_engine_cases_results_documents_and_migrations():
    pins = pinned()
    assert len(pins) >= 60 and all(len(h) == 64 for h in pins.values())
    for needle in ("backend/geo/territory.py", "backend/geo/real_world_sets.py", "backend/geo/evaluation.py", "docs/results/geo_eval_p32a1_development_results.json",
                   "docs/results/geo_eval_p32a1_acceptance_results.json", "docs/results/geo_eval_p32a1_freeze.json", "docs/GEOGRAPHIC_BENCHMARK_RESULTS.md",
                   "docs/GEOGRAPHIC_BENCHMARK_LIMITATIONS.md", "docs/GEOGRAPHIC_DATA_PROVENANCE.md", "docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md"):
        assert needle in pins, needle
    assert any(p.startswith("backend/migrations/") for p in pins)
    assert not REBRANDED & set(pins)


def test_pinned_files_are_byte_identical_to_the_p32a1_baseline():
    if not (ROOT / "backend" / "geo").exists():
        pytest.skip("geo package not shipped")
    changed, missing = [], []
    for rel, h in pinned().items():
        p = ROOT / rel
        if not p.exists():
            missing.append(rel)
        elif hashlib.sha256(p.read_bytes()).hexdigest() != h:
            changed.append(rel)
    assert not changed and not missing, f"frozen P3.2a.1 files changed or missing: changed={changed} missing={missing}. Historical documents change only through an erratum."


def test_no_unpinned_file_appeared_in_the_frozen_directories():
    if not (ROOT / "backend" / "geo").exists():
        pytest.skip("geo package not shipped")
    pins = set(pinned())
    present = set()
    for d in ("backend/geo", "backend/migrations", "docs/results"):
        present |= {str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert present <= pins, sorted(present - pins)
    app = {str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "backend" / "app").glob("*.py")}
    assert app - REBRANDED <= pins, sorted(app - REBRANDED - pins)


def test_the_rebranded_files_changed_only_in_their_user_visible_strings():
    """main.py: the title / description of the API. exporter.py: the CSV metadata line. Everything else about them is behaviour and is covered by the existing API and export tests."""
    main = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    exp = (ROOT / "backend" / "app" / "exporter.py").read_text(encoding="utf-8")
    assert 'FastAPI(title="FireWorks API"' in main and "Indonesia Fire Intelligence API" not in main
    assert "# FireWorks - Indonesia Fire Intelligence - observation export" in exp
