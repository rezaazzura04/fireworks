"""Tests that need a file on YOUR machine (the real 38-province GeoJSON) are opt-in, so the default suite gives the same answer everywhere.
ORIGIN: added in the FireWorks hardening round. Before it, those tests ran whenever the file happened to exist and failed when a different boundary file
was present. Run them deliberately:   set FIREWORKS_TEST_REAL_BOUNDARIES=1   (PowerShell: $env:FIREWORKS_TEST_REAL_BOUNDARIES = "1")   then   python -m pytest"""
import os
from pathlib import Path

OPT_IN_VARIABLE = "FIREWORKS_TEST_REAL_BOUNDARIES"


def real_boundary_tests_enabled(path: Path) -> bool:
    return os.environ.get(OPT_IN_VARIABLE) == "1" and Path(path).exists()
