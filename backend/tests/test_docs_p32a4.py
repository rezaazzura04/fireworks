"""P3.2a.4 documentation guards: the findings keep both root causes, the erratum to the P3.2a.3 document, the provenance rule, the honest split between measured and derived skip reasons, and the strict
acceptance rule. They pin commitments; they cannot prove a document true. HERMETIC."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent


def doc():
    p = ROOT / "docs" / "P3_2A4_WINDOWS_FINDINGS.md"
    if not p.exists():
        pytest.skip("docs not shipped")
    return p.read_text(encoding="utf-8")


def test_the_findings_keep_both_immutable_baselines_and_both_root_causes():
    t = doc()
    for needle in ("82ef5ce19c6e9dd7b174a29ea5053f3e04d25c8eb6c0f80de2a3bc66c72b834a", "7801f18975193c01729975e77210fe2d86b8db19128624623dd0b948ae6e2f94", "immutable",
                   "WinError 10106", "SYSTEMROOT", "Winsock", "exactly `[\"socket.gethostname\"]`", "two events", "1150 passed, 13 skipped, **6 failed**",
                   "test-harness defects", "No network, database, `.env`, subprocess or geographic event occurred"):
        assert needle in t, needle


def test_the_findings_correct_the_p323_document_by_erratum_and_say_so():
    t = doc()
    assert "Erratum to `docs/P3_2A3_WINDOWS_FINDINGS.md`" in t and "too broad" in t and "premature" in t and "unjustified assumption" in t
    p3 = ROOT / "docs" / "P3_2A3_WINDOWS_FINDINGS.md"
    if p3.exists():
        assert "R1 was wrong" in p3.read_text(encoding="utf-8")                # the immutable document is not edited


def test_the_findings_describe_the_provenance_rule_and_the_hook_first_design():
    t = doc()
    for needle in ("provenance, not a count", "immediate caller is the function `_node`", "module name **and** file path", "Any number", "not a module-name allowlist", "installed before anything else",
                   "records **and blocks**", "creation window", "ALLOW_SOCKET_CREATION", "real loopback TCP listener", "no connection and no datagram", "allowlist", "static ban", "21 mutants", "all 21 are now caught"):
        assert needle in t, needle


def test_the_findings_separate_measured_from_derived_skip_reasons_and_list_thirteen():
    t = doc()
    rows = [l for l in t.splitlines() if re.match(r"^\| (\d+(-\d+)?) \| `test_", l)]
    numbers = []
    for l in rows:
        a = re.match(r"^\| (\d+)(?:-(\d+))? \|", l)
        numbers += list(range(int(a.group(1)), int(a.group(2) or a.group(1)) + 1))
    assert sorted(numbers) == list(range(1, 14))
    for needle in ("counts only", "MEASURED on Linux", "DERIVED from the code", "NOT yet observed on Windows", "1150 passed + 13 skipped + 6 failed = **1169**", "every skipped test must be one of the 13 above",
                   "by erratum, not hidden", "failed = 0"):
        assert needle in t, needle
    assert "@" not in re.sub(r"`[^`]*`", "", t).replace("@pytest", "")        # no unreplaced placeholder token


def test_the_findings_state_what_remains_not_verified():
    t = doc()
    assert "NOT VERIFIED" in t and "browser / WebGL" in t and "live NASA" in t and "Windows 11" in t
