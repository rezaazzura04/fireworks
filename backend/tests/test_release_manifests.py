"""Release hygiene: pinned dependencies, install instructions that match the manifests, documented configuration. No network, no install."""
import re
from pathlib import Path

import pytest

from app.config import Settings

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent


def requirement_lines(name):
    return [l.strip() for l in (BACKEND / name).read_text().splitlines() if l.strip() and not l.strip().startswith("#")]


def pkg(line):
    return re.split(r"[\[=<>!~ ]", line, maxsplit=1)[0].lower().replace("_", "-")


def test_every_runtime_and_dev_requirement_is_pinned_with_double_equals():
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in requirement_lines(name):
            if line.startswith("-r "):
                continue
            assert re.match(r"^[A-Za-z0-9_.-]+(\[[a-z,]+\])?==\d+(\.\d+)*$", line), f"{name}: '{line}' is not an exact pin"


def test_dev_requirements_include_the_runtime_file_and_nothing_unpinned():
    assert "-r requirements.txt" in requirement_lines("requirements-dev.txt")


def test_the_constraints_file_pins_every_direct_dependency_to_the_same_version():
    constraints = {pkg(l): l.split("==")[1] for l in requirement_lines("constraints.txt")}
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in requirement_lines(name):
            if line.startswith("-r "):
                continue
            assert constraints.get(pkg(line)) == line.split("==")[1], f"{line} differs from constraints.txt ({constraints.get(pkg(line))})"
    assert all("==" in l for l in requirement_lines("constraints.txt"))


def test_every_third_party_package_the_code_imports_directly_is_a_declared_requirement():
    declared = {pkg(l) for l in requirement_lines("requirements-dev.txt") + requirement_lines("requirements.txt") if not l.startswith("-r ")}
    imports = set()
    for path in [*(BACKEND / "app").rglob("*.py"), *(BACKEND / "scripts").rglob("*.py")]:
        imports |= set(re.findall(r"^(?:import|from)\s+(numpy|shapely|httpx|dotenv|fastapi|uvicorn|starlette|pydantic)\b", path.read_text(), re.M))
    mapped = {"dotenv": "python-dotenv"}
    for name in imports:
        if name in ("starlette", "pydantic"):          # transitive through fastapi, not imported by the app today; if it starts to be, declare it
            raise AssertionError(f"{name} is imported directly: declare and pin it")
        assert mapped.get(name, name) in declared, f"{name} is imported but not declared in the manifests"


def test_install_instructions_in_the_docs_use_the_constraints_file():
    """README.md must carry the pinned install line. docs/WINDOWS_HANDOFF.md is checked only when it exists (a re-packed ZIP may omit docs/: that must not fail the suite)."""
    docs = [ROOT / "README.md"] + [d for d in (ROOT / "docs" / "WINDOWS_HANDOFF.md",) if d.exists()]
    for doc in docs:
        text = doc.read_text()
        assert "pip install -r requirements-dev.txt -c constraints.txt" in text, doc.name
        assert not re.search(r"pip install -r requirements-dev\.txt(?! -c constraints\.txt)", text), f"{doc.name} still has an unconstrained install line"


def test_the_quality_gate_threshold_is_documented_and_its_example_matches_the_code_default():
    env = (ROOT / ".env.example").read_text()
    m = re.search(r"^MAX_REJECT_RATIO=([0-9.]+)$", env, re.M)
    assert m and float(m.group(1)) == Settings().max_reject_ratio
    assert "`MAX_REJECT_RATIO`" in (ROOT / "README.md").read_text()


# test_the_release_tree_contains_no_env_file_database_or_source_map (Batch 1) was REMOVED in the hardening round: it walked the developer's whole working
# folder, so it failed whenever backend/.env, fire.db or a backup legitimately existed there. Its job is done, correctly, by
# tests/test_make_release.py::test_packaging_the_real_project_never_ships_secrets_databases_or_backups (it asserts what the ZIP may contain, not what the folder contains).


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# P2 documentation corrections. ORIGIN: added in the P2 round. HERMETIC: only reads the shipped README / .env.example / (if present) docs/WINDOWS_HANDOFF.md.
# ---------------------------------------------------------------------------------------------------------------------------------------------------
NOAA_UPDATE3_URL = ("https://www.nesdis.noaa.gov/news/update-3-cessation-of-suomi-national-polar-orbiting-partnership-s-npp-data-users-"
                    "november-02-2026-1540-utc-and-decommissioning-issued-october-30-2026-1400-utc")


def _handoff():
    p = ROOT / "docs" / "WINDOWS_HANDOFF.md"
    return p.read_text() if p.exists() else None


def test_env_example_declares_the_noaa_update_3_snpp_cutoff_and_it_parses_into_the_right_instant():
    """2026-11-02 15:40 UTC (NOAA Update #3, 30 Oct 2026). Checks the shipped example parses, and the lifecycle flips exactly at that second."""
    from datetime import datetime, timedelta, timezone
    from app.status import source_lifecycle
    line = next(l for l in (ROOT / ".env.example").read_text().splitlines() if l.startswith("SOURCE_RETIREMENTS="))
    assert line == "SOURCE_RETIREMENTS=VIIRS_SNPP_NRT=2026-11-02T15:40:00Z"
    name, _, stamp = line.split("=", 1)[1].partition("=")
    s = Settings(source_retirements=((name, stamp),)).validate()
    at = s.retire_at("VIIRS_SNPP_NRT")
    assert at == datetime(2026, 11, 2, 15, 40, tzinfo=timezone.utc)
    assert source_lifecycle(at, at - timedelta(seconds=1))["lifecycle"] == "retiring"
    assert source_lifecycle(at, at)["lifecycle"] == "retired"


def test_env_example_and_readme_record_the_official_source_and_say_the_setting_must_be_rechecked():
    for name, text in ((".env.example", (ROOT / ".env.example").read_text()), ("README.md", (ROOT / "README.md").read_text())):
        assert NOAA_UPDATE3_URL in text, name
        assert "15:40" in text and "re-check" in text.lower(), name
    readme = (ROOT / "README.md").read_text()
    assert "Update #3" in readme and "supersedes" in readme and "not hard-coded" in readme


def test_no_shipped_document_still_presents_the_superseded_13_00_utc_time_as_current():
    for name, text in ((".env.example", (ROOT / ".env.example").read_text()), ("README.md", (ROOT / "README.md").read_text()), ("handoff", _handoff() or "")):
        for line in text.splitlines():
            if "13:00" in line or "T13:00:00Z" in line:
                assert any(w in line.lower() for w in ("supersede", "older", "update #2", "moved", "still show", "repeats", "changed", "then")), f"{name}: stale 13:00 reference: {line[:120]}"


def test_the_windows_handoff_matches_the_real_folder_layout_and_has_no_stale_counts():
    text = _handoff()
    if text is None:
        pytest.skip("docs/WINDOWS_HANDOFF.md not shipped in this archive")
    assert '"$dst\\FireWorks"' in text                                          # the folder inside the ZIP is FireWorks
    assert not re.search(r'\$new\s*=\s*"[^"]*indonesia-fire-intelligence', text)
    assert "indonesia-fire-intelligence-v3-2026-10-29.zip" not in text           # outdated ZIP name
    assert "FireWorks-*.zip" in text                                             # the newest FireWorks-*.zip is found, no file name hard-coded
    assert not re.search(r"expected:\s*\d+\s+passed", text, re.I) and not re.search(r"\b\d{3}\s+passed\b", text)      # no hard-coded test counts
    assert "boundaries" in text and "make_release" in text and "NOT VERIFIED" in text


def test_readme_does_not_hard_code_test_or_smoke_check_counts():
    text = (ROOT / "README.md").read_text()
    assert not re.search(r"checks \d+ things", text) and not re.search(r"\b\d{3}\s+passed\b", text)
