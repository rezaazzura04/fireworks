"""P3.2a.3 documentation guards: the Windows findings keep the root cause, the corrected audit statements, the complete list of 13 skips and the strict acceptance rule. They pin commitments; they cannot prove a document true. HERMETIC."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent


def doc():
    p = ROOT / "docs" / "P3_2A3_WINDOWS_FINDINGS.md"
    if not p.exists():
        pytest.skip("docs not shipped")
    return p.read_text(encoding="utf-8")


def test_the_findings_state_the_root_cause_and_keep_p322_immutable():
    t = doc()
    for needle in ("82ef5ce19c6e9dd7b174a29ea5053f3e04d25c8eb6c0f80de2a3bc66c72b834a", "immutable", "socket.gethostname", "platform._node", "shapely", "false positive of the test harness, not a product defect",
                   "no `socket.connect`, no `socket.sendto`", "Windows 10 Pro 22H2", "1127 passed, 13 skipped, **1 failed**"):
        assert needle in t, needle


def test_the_findings_disclose_the_assistants_two_wrong_statements():
    t = doc()
    assert "R1 was wrong" in t and "SYSTEMROOT" in t and "The skip expectation was incomplete" in t and "stricter" in t


def test_the_findings_list_all_thirteen_skips_and_the_arithmetic():
    t = doc()
    rows = [l for l in t.splitlines() if re.match(r"^\| (\d+(-\d+)?) \| `test_", l)]
    numbers = []
    for l in rows:
        a = re.match(r"^\| (\d+)(?:-(\d+))? \|", l)
        numbers += list(range(int(a.group(1)), int(a.group(2) or a.group(1)) + 1))
    assert sorted(numbers) == list(range(1, 14))
    assert "1134 passed + 7 skipped = **1141**" in t and "1127 passed + 13 skipped + 1 failed = **1141**" in t
    assert "INFERRED" in t and "every skipped test must be one of the 13 above" in t and "1156 passed, 13 skipped, 0 failed" in t


def test_the_findings_describe_the_single_exception_and_what_stays_unverified():
    t = doc()
    for needle in ("**exactly one exception**", "`sys.platform == \"win32\"`", "`platform.py`", "static ban", "records and blocks", "NOT VERIFIED"):
        assert needle in t, needle
    assert "browser / WebGL" in t and "live NASA" in t
