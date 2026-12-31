"""P3.2a geographic benchmark. The SYNTHETIC realm tests the machinery; the REAL_WORLD case table is tested for honesty (labels, unchanged coordinates, coverage), not for results:
no real layer is shipped, so no real-world result exists in this repository."""
import hashlib
import json

import pytest
from shapely.geometry import box

from app.control_points import CONTROL_POINTS, OPEN_SEA
from geo import benchmark as bm, synthetic, territory as T
from geo.benchmark_cases import CATEGORIES, REAL_WORLD_CATEGORY_GAPS, BenchmarkCase, real_world_cases
from scripts import geo_benchmark
from tests.geo_fixtures import make_layers

PARAMS = T.Parameters(**synthetic.TEST_ONLY_PARAMETERS)


def dev(): return [c for c in synthetic.cases() if c.split == "development"]
def acc(): return [c for c in synthetic.cases() if c.split == "acceptance"]


def test_every_required_category_has_synthetic_cases_in_both_splits():
    for split in ("development", "acceptance"):
        assert {c.category for c in synthetic.cases() if c.split == split} == set(CATEGORIES), split
    assert set(CATEGORIES) == {"inland", "coastal", "small_island", "country_border", "provincial_border", "sea", "outside_all_provinces", "invalid_coordinates"}


def test_development_and_acceptance_cases_are_disjoint_in_ids_and_in_coordinates():
    d = {(str(c.lat), str(c.lon)) for c in dev()}
    a = {(str(c.lat), str(c.lon)) for c in acc()}
    assert not d & a and not {c.case_id for c in dev()} & {c.case_id for c in acc()}


def test_synthetic_development_run_has_no_false_assignment_and_reports_abstentions_separately():
    rep = bm.evaluate_development(dev(), synthetic.layers(l3=True, l4=True), PARAMS)
    t = rep["totals"]
    assert rep["realm"] == "SYNTHETIC" and "says nothing about real-world accuracy" in rep["claims"]
    assert (t["false_indonesian"], t["false_foreign"], t["false_water"], t["false_other"], t["false_province"]) == (0, 0, 0, 0, 0) and rep["false_assignment_case_ids"] == []
    assert t["n"] == 16 and t["consistent"] + t["abstain"] == 16 and t["abstain"] == 3
    abstained = {r["case_id"] for r in rep["cases"] if r["outcome"] == "ABSTAIN"}
    assert abstained == {"syn-d-border-near", "syn-d-province-over-foreign", "syn-d-shoreline"}
    assert rep["categories_without_cases"] == [] and rep["freeze_fingerprint_to_use_for_acceptance"] == PARAMS.fingerprint()
    json.dumps(rep, allow_nan=False, default=str)


def test_abstain_cases_list_possible_causes_as_possible_with_cause_status_unknown():
    rep = bm.evaluate_development(dev(), synthetic.layers(), PARAMS)
    row = next(r for r in rep["cases"] if r["case_id"] == "syn-d-shoreline")
    assert row["outcome"] == "ABSTAIN" and row["cause_status"] == "UNKNOWN" and "coastline_generalisation" in row["possible_miss_causes"]
    ok = next(r for r in rep["cases"] if r["case_id"] == "syn-d-inland-a")
    assert ok["possible_miss_causes"] == [] and ok["cause_status"] == "NOT_APPLICABLE"


def test_acceptance_needs_the_frozen_fingerprint_and_rejects_changed_parameters_and_development_cases():
    layers = synthetic.layers()
    frozen = bm.evaluate_development(dev(), layers, PARAMS)["freeze_fingerprint_to_use_for_acceptance"]
    with pytest.raises(bm.BenchmarkProtocolError):
        bm.evaluate_acceptance(acc(), layers, PARAMS, frozen_fingerprint=None)
    with pytest.raises(bm.BenchmarkProtocolError, match="differ from the frozen"):
        bm.evaluate_acceptance(acc(), layers, T.Parameters(t_land_m=3001.0, t_coast_m=1000.0, t_border_m=3000.0, t_gap_m=500.0), frozen_fingerprint=frozen)
    with pytest.raises(bm.BenchmarkProtocolError):
        bm.evaluate_acceptance(dev(), layers, PARAMS, frozen_fingerprint=frozen)
    with pytest.raises(bm.BenchmarkProtocolError):
        bm.evaluate_development(acc(), layers, PARAMS)
    rep = bm.evaluate_acceptance(acc(), layers, PARAMS, frozen_fingerprint=frozen)
    assert rep["frozen_fingerprint"] == frozen and rep["totals"]["n"] == len(acc()) and rep["false_assignment_case_ids"] == []


def test_synthetic_and_real_world_cases_cannot_be_mixed_in_one_report():
    with pytest.raises(bm.BenchmarkProtocolError):
        bm.evaluate(dev() + real_world_cases(), synthetic.layers(), PARAMS)


# ---- the metric itself must catch false assignments (mutation-style: deliberately wrong layers) ----
def case(kind, lat, lon, prov=None, cat="inland"):
    return BenchmarkCase("c", "c", cat, lat, lon, "SYNTHETIC", "development", "SYNTHETIC", kind, prov, None, "SYNTHETIC_BY_CONSTRUCTION")


def test_false_indonesian_false_foreign_false_water_and_false_province_are_each_detected():
    good = synthetic.layers()
    wrong_land = make_layers({"SYN-A": box(110, 0, 111, 1)}, [box(109.98, -0.02, 113, 1.0)])      # the foreign country is missing: foreign land becomes Indonesian
    assert bm.judge(case("FOREIGN_LAND", 0.2, 112.6), T.classify_point(0.2, 112.6, wrong_land, PARAMS))["outcome"] == "FALSE_INDONESIAN"
    assert bm.judge(case("WATER", 0.5, 110.3), T.classify_point(0.5, 110.3, good, PARAMS))["outcome"] == "FALSE_INDONESIAN"
    assert bm.judge(case("IDN_LAND", 0.2, 112.6), T.classify_point(0.2, 112.6, good, PARAMS))["outcome"] == "FALSE_FOREIGN"
    assert bm.judge(case("IDN_LAND", 3.0, 111.0), T.classify_point(3.0, 111.0, good, PARAMS))["outcome"] == "FALSE_WATER"
    j = bm.judge(case("IDN_LAND", 0.5, 110.3, prov="SYN-B"), T.classify_point(0.5, 110.3, good, PARAMS))
    assert j["outcome"] == "CONSISTENT" and j["false_province"] is True                          # right kind, wrong province: counted separately
    assert bm.judge(case("FOREIGN_LAND", 0.5, 110.3), T.classify_point(0.5, 110.3, good, PARAMS))["false_province"] is True
    rep = bm.evaluate([case("FOREIGN_LAND", 0.2, 112.6)], wrong_land, PARAMS)
    assert rep["totals"]["false_indonesian"] == 1 and rep["false_assignment_case_ids"] == ["c"]


def test_abstention_is_neither_correct_nor_wrong_and_unscored_cases_are_not_counted_as_either():
    layers = synthetic.layers()
    assert bm.judge(case("WATER", 1.005, 110.5), T.classify_point(1.005, 110.5, layers, PARAMS))["outcome"] == "ABSTAIN"
    assert bm.judge(case(None, 0.5, 110.3), T.classify_point(0.5, 110.3, layers, PARAMS))["outcome"] == "UNSCORED"
    assert bm.judge(case("INVALID", 0.0, 0.0), T.classify_point(0.0, 0.0, layers, PARAMS))["outcome"] == "CONSISTENT"
    assert bm.judge(case("INVALID", 0.5, 110.3), T.classify_point(0.5, 110.3, layers, PARAMS))["outcome"].startswith("FALSE_")


def test_with_no_tolerance_adopted_the_synthetic_benchmark_abstains_instead_of_guessing():
    rep = bm.evaluate_development(dev(), synthetic.layers(), T.Parameters())
    assert rep["totals"]["false_indonesian"] == rep["totals"]["false_foreign"] == rep["totals"]["false_water"] == 0 and rep["totals"]["abstain"] > 3


# ---- the real-world case table: honesty, coverage, unchanged coordinates ----
def test_real_world_cases_are_all_ground_truth_unknown_development_only_and_labelled():
    rc = real_world_cases()
    assert rc and {c.ground_truth for c in rc} == {"UNKNOWN"} and {c.split for c in rc} == {"development"} and {c.realm for c in rc} == {"REAL_WORLD"}
    assert {c.coordinate_status for c in rc} <= {"ESTIMATED", "REPOSITORY_CONTROL_POINT", "P31_DOCUMENTED", "INVALID_BY_DESIGN"}
    assert {"ESTIMATED", "REPOSITORY_CONTROL_POINT", "P31_DOCUMENTED"} <= {c.coordinate_status for c in rc}
    assert not [c for c in rc if c.split == "acceptance"]                                           # no real-world acceptance set exists: needs an independent reference


def test_real_world_cases_cover_the_p31_cases_and_every_category_but_the_documented_gap():
    rc = real_world_cases()
    names = " | ".join(c.name for c in rc)
    for must in ("Jayapura", "Ambon", "Bengkulu", "Dobo", "Wangi-Wangi", "Waisai", "Sumbawa", "Arafura", "Papua New Guinea", "Timor-Leste"):
        assert must in names, must
    assert {c.category for c in rc} == set(CATEGORIES) - set(REAL_WORLD_CATEGORY_GAPS) and set(REAL_WORLD_CATEGORY_GAPS) == {"provincial_border"}
    assert all(c.possible_miss_causes for c in rc if c.coordinate_status == "ESTIMATED")


def test_repository_and_documented_coordinates_are_exactly_the_ones_that_already_existed():
    cp = {n: (la, lo) for n, la, lo, *_ in CONTROL_POINTS}
    sea = {n: (la, lo) for n, la, lo in OPEN_SEA}
    by_name = {c.name: c for c in real_world_cases()}
    for name, key in (("Palangka Raya", "Palangka Raya"), ("Wamena", "Wamena"), ("Pekanbaru", "Pekanbaru"), ("Jayapura", "Jayapura"), ("Ambon", "Ambon"), ("Bengkulu", "Bengkulu")):
        assert (by_name[name].lat, by_name[name].lon) == cp[key], name
    for name, key in (("Banda Sea", "Banda Sea"), ("Indian Ocean", "Indian Ocean"), ("Pacific", "Pacific")):
        assert (by_name[name].lat, by_name[name].lon) == sea[key]
    assert (by_name["Dobo (Aru Islands)"].lat, by_name["Dobo (Aru Islands)"].lon) == (-5.77, 134.22)             # docs/TERRITORIAL_CLASSIFICATION_DESIGN.md section 12
    assert (by_name["Arafura Sea, NOAA-20 25 Oct cluster"].lat, by_name["Arafura Sea, NOAA-20 25 Oct cluster"].lon) == (-9.5, 134.3)


def test_the_real_world_coordinates_are_pinned_so_that_nobody_adjusts_them_to_look_good():
    blob = json.dumps([(c.case_id, str(c.lat), str(c.lon), c.expected_kind, c.expected_province_code, c.expected_country) for c in real_world_cases()], sort_keys=True)
    assert hashlib.sha256(blob.encode()).hexdigest() == "edaa634e52132184ead47c967e7d61974c1274641d2224292e556ae2a572ca9a", "the real-world case table changed: if this is deliberate, record why in docs/GEOGRAPHIC_BENCHMARK.md and update the pin"


def test_expected_province_codes_of_real_cases_are_official_codes_from_the_mapping():
    from geo import province_codes
    for c in real_world_cases():
        if c.expected_province_code:
            assert c.expected_province_code in province_codes.BY_CODE


# ---- CLI ----
def test_cli_exit_codes(tmp_path, capsys):
    base = ["--realm", "synthetic", "--test-parameters"]
    assert geo_benchmark.main(base + ["--split", "development", "--report", str(tmp_path / "r.json")]) == 0
    rep = json.loads((tmp_path / "r.json").read_text())
    assert geo_benchmark.main(base + ["--split", "acceptance"]) == 2
    assert geo_benchmark.main(base + ["--split", "acceptance", "--frozen-fingerprint", rep["freeze_fingerprint_to_use_for_acceptance"]]) == 0
    assert geo_benchmark.main(base + ["--split", "acceptance", "--frozen-fingerprint", "pf-0000000000000000"]) == 2
    assert geo_benchmark.main(["--realm", "real", "--split", "development", "--t-coast-m", "1"]) == 2          # no layer files
    assert geo_benchmark.main(["--realm", "real", "--split", "acceptance", "--t-coast-m", "1"]) == 2
    assert geo_benchmark.main(["--realm", "real", "--split", "development", "--test-parameters"]) == 2
    capsys.readouterr()


def test_cli_without_explicit_tolerances_leaves_them_unset(capsys):
    assert geo_benchmark.main(["--realm", "synthetic", "--split", "development"]) == 0
    out = capsys.readouterr().out
    assert '"t_land_m": null' in out and '"t_coast_m": null' in out
