"""Explicit pass/fail criteria for boundary files. Files are built in memory from the control points: syntactically valid
GeoJSON that is geographically good or bad in specific ways. A file that matches nothing must never pass."""
import json
from pathlib import Path

import pytest

from tests.local_data import real_boundary_tests_enabled

from app.boundaries import Boundaries, BoundaryError
from app.control_points import CONTROL_POINTS, EXPECTED_PROVINCES, OPEN_SEA
from tests.boundary_builders import COASTAL, PAD, build, rect, write
from app.qualification import COASTAL_SNAP_KM, qualify
from scripts.validate_boundaries import main as validate_main

REAL = Path(__file__).resolve().parent.parent / "data" / "boundaries" / "indonesia-38-provinces.geojson"
needs_real = pytest.mark.skipif(not real_boundary_tests_enabled(REAL), reason="opt-in local-data test: needs the fetched 38-province file AND FIREWORKS_TEST_REAL_BOUNDARIES=1 (see tests/local_data.py)")
def q(tmp_path, fc, snap=0.0, **kw):
    return qualify(Boundaries.from_file(write(tmp_path, fc), snap_km=snap), **kw)


def test_expected_province_list_is_the_38_current_names():
    assert len(EXPECTED_PROVINCES) == 38 and {"Papua Selatan", "Papua Pegunungan", "Papua Barat Daya", "Kalimantan Utara"} <= EXPECTED_PROVINCES


def test_good_file_passes_strict_and_with_snap(tmp_path):
    for snap in (0.0, 5.0):
        r = q(tmp_path, build(), snap)
        assert r.passed and r.failures == [] and r.stats["correct"] == 41 and r.stats["wrong"] == 0 and r.stats["sea_matched"] == 0


def test_three_known_coastal_misses_are_allowed_in_strict_mode_only_as_unmatched(tmp_path):
    fc = build(shift_coastal=0.02)                          # Jayapura/Ambon/Bengkulu ~2.2 km outside, like the real simplified file
    r = q(tmp_path, fc)
    assert r.passed and (r.stats["correct"], r.stats["unmatched_coastal"], r.stats["wrong"]) == (38, 3, 0)
    assert q(tmp_path, fc, snap=1.0).passed                   # snap below 3 km cannot be expected to fix them
    r5 = q(tmp_path, fc, snap=5.0)
    assert r5.passed and r5.stats["correct"] == 41             # with a tolerance that covers the misses they become correct


def test_coastal_points_must_be_fixed_once_snap_is_large_enough_to_fix_them(tmp_path):
    r = q(tmp_path, build(shift_coastal=0.05), snap=COASTAL_SNAP_KM)     # ~5.5 km off: a 3 km tolerance cannot reach them
    assert not r.passed and any("coastal" in f and "unmatched although snap" in f for f in r.failures)


def test_minimum_correct_is_enforced(tmp_path):
    fc = build(shift_coastal=0.02)
    assert not q(tmp_path, fc, min_correct=41).passed                    # 38 correct < 41
    assert q(tmp_path, fc, min_correct=38).passed


def test_wrong_feature_count_and_names_fail(tmp_path):
    papua_new = {"Papua Selatan", "Papua Tengah", "Papua Pegunungan", "Papua Barat Daya"}
    r = q(tmp_path, build(drop=papua_new))                                # an older 34-province file
    assert not r.passed and any("expected 38 features, found 34" in f for f in r.failures) and any("Papua Selatan" in f for f in r.failures)
    assert any("not attributed" in f for f in r.failures)                  # and their cities are unmatched
    r = q(tmp_path, build(extra=["Provinsi Palsu"]))
    assert not r.passed and any("found 39" in f for f in r.failures) and any("Provinsi Palsu" in f for f in r.failures)
    r = q(tmp_path, build(rename={"Riau": "Riow"}))
    assert not r.passed and any("missing expected provinces" in f and "Riau" in f for f in r.failures)


def test_syntactically_valid_but_geographically_useless_files_never_pass(tmp_path):
    r = q(tmp_path, build(far=True))                                       # 38 correctly named, valid polygons ... in the wrong continent
    assert not r.passed and r.stats["correct"] == 0 and r.stats["wrong"] == 0 and r.stats["unmatched_other"] == 38
    assert any("only 0 of 41" in f for f in r.failures) and any("non-coastal" in f for f in r.failures)
    r = q(tmp_path, build(far=True), snap=5.0)
    assert not r.passed                                                    # "everything unattributed" is not success in any mode


def test_wrong_attribution_fails_even_if_everything_else_is_fine(tmp_path):
    r = q(tmp_path, build(swap=("Riau", "Jambi")))
    assert not r.passed and r.stats["wrong"] >= 2 and any("WRONG" in f for f in r.failures)


def test_one_missing_non_coastal_point_fails(tmp_path):
    r = q(tmp_path, build(remove_point="Kalimantan Tengah"))               # Palangka Raya and Sampit fall outside
    assert not r.passed and any("non-coastal" in f and "Palangka Raya" in f for f in r.failures)


def test_open_sea_matched_to_land_fails(tmp_path):
    r = q(tmp_path, build(sea_into=("Jawa Tengah", -4.5)))                 # the polygon now reaches the Java Sea point (-5, 110)
    assert not r.passed and r.stats["sea_matched"] >= 1 and any("open-sea" in f for f in r.failures)
    assert any(s[0] == "Java Sea" for s in OPEN_SEA)


def test_swapped_axes_are_rejected_as_invalid_by_the_loader(tmp_path):
    with pytest.raises(BoundaryError, match="wrong CRS"):
        Boundaries.from_file(write(tmp_path, build(swap_axes=True)))


# ---------------- the command line contract: exit codes and messages ----------------
def test_cli_exit_codes_and_messages(tmp_path, capsys):
    assert validate_main([write(tmp_path, build(), "ok.geojson"), "--name-prop", "PROVINSI"]) == 0
    assert "RESULT: PASS" in capsys.readouterr().out
    assert validate_main([write(tmp_path, build(far=True), "far.geojson")]) == 1            # parses fine, fails the criteria (was exit 0 before)
    out = capsys.readouterr().out
    assert "RESULT: FAIL" in out and "only 0 of 41" in out
    assert validate_main([write(tmp_path, build(drop={"Papua Selatan"}), "34.geojson")]) == 1
    assert "expected 38 features, found 37" in capsys.readouterr().out
    assert validate_main([write(tmp_path, build(swap=("Riau", "Jambi")), "swap.geojson")]) == 1
    assert "WRONG" in capsys.readouterr().out
    bad = tmp_path / "bad.geojson"; bad.write_text("not json")
    assert validate_main([str(bad)]) == 2 and "RESULT: FAIL" in capsys.readouterr().out
    assert validate_main([str(tmp_path / "missing.geojson")]) == 2
    assert validate_main([write(tmp_path, build(shift_coastal=0.02), "coast.geojson")]) == 0               # 3 coastal misses tolerated in strict mode
    assert validate_main([write(tmp_path, build(shift_coastal=0.02), "coast2.geojson"), "--min-correct", "41"]) == 1
    assert validate_main([write(tmp_path, build(shift_coastal=0.02), "coast3.geojson"), "--snap-km", "5"]) == 0
    capsys.readouterr()


@needs_real
def test_real_file_passes_in_both_modes():
    assert validate_main([str(REAL)]) == 0 and validate_main([str(REAL), "--snap-km", "5"]) == 0
    r = qualify(Boundaries.from_file(REAL))
    assert r.passed and (r.stats["correct"], r.stats["unmatched_coastal"], r.stats["wrong"], r.stats["sea_matched"], r.stats["features"]) == (38, 3, 0, 0, 38)
