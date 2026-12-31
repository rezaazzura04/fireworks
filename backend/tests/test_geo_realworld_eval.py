"""P3.2a.1 evaluation runner (scripts/geo_realworld_eval.py): protocol, refusal paths, determinism, read-only inputs, perturbation geometry, report schema.
Runs on a SYNTHETIC mini reference set (boxes); it says nothing about real data. The optional real-data run is opt-in (FIREWORKS_GEO_REFDATA_DIR, never needed, never required)."""
import hashlib
import json
import math
import os
from pathlib import Path

import pytest
from shapely.geometry import box, mapping

from geo.geodesy import vincenty_inverse_m
from scripts import geo_realworld_eval as run_mod
from tests.test_geo_real_world_sets import FROZEN_ACC_SHA256, canon, rows

IDN, PNG, MYS = box(100, -6, 112, 2), box(112, -6, 116, 2), box(100, 2, 112, 4)


def feat(geom, **props):
    return {"type": "Feature", "properties": props, "geometry": mapping(geom)}


def write(d: Path, rel: str, feats):
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")


@pytest.fixture()
def mini(tmp_path):
    countries = [feat(g, ADM0_A3=c) for c, g in (("IDN", IDN), ("PNG", PNG), ("MYS", MYS))]
    for rel in ("ne511/ne_10m_admin_0_countries.geojson", "ne511/ne_50m_admin_0_countries.geojson", "ne500/ne_10m_admin_0_countries.geojson", "ne511/ne_10m_admin_0_countries_idn.geojson"):
        write(tmp_path, rel, countries)
    write(tmp_path, "ne511/ne_10m_admin_1_states_provinces.geojson", [feat(box(100, -6, 106, 2), adm0_a3="IDN", name="Riau"), feat(box(106, -6, 112, 2), adm0_a3="IDN", name="Jambi")])
    bow = {"type": "Polygon", "coordinates": [[[106, -6], [112, 2], [112, -6], [106, 2], [106, -6]]]}            # an invalid (self-intersecting) legacy feature, to exercise the repair path
    write(tmp_path, "legacy/indonesia-38-provinces.geojson", [feat(box(100, -6, 106, 2), PROVINSI="Riau", KODE_PROV="14"), {"type": "Feature", "properties": {"PROVINSI": "Jambi", "KODE_PROV": "15"}, "geometry": bow}])
    return tmp_path


def digest(d: Path):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in d.rglob("*.geojson")}


def test_the_grid_is_fixed_has_no_default_and_its_hash_is_pinned():
    assert list(run_mod.GRID) == ["C0_unset", "C1_1km", "C2_p31_candidate_3km", "C3_5km", "C4_10km"]
    assert run_mod.GRID["C0_unset"] == {} and run_mod.GRID["C2_p31_candidate_3km"] == dict(t_land_m=3000.0, t_gap_m=500.0, t_coast_m=1000.0, t_border_m=3000.0)
    assert run_mod.grid_sha256() == "4cd0362d3d5f767546fb4d5a82e249e6fa8c1770e1fc3e92e5ec695e71049e68", "the experiment grid changed after it was frozen: record it in the changelog"
    assert run_mod.PERTURB_M == (100.0, 500.0, 1000.0)


def test_acceptance_is_refused_without_the_frozen_hashes_and_with_wrong_ones(mini, tmp_path, capsys):
    out = tmp_path / "acc.json"
    assert run_mod.main(["--data-dir", str(mini), "--split", "acceptance", "--out", str(out)]) == 2
    assert run_mod.main(["--data-dir", str(mini), "--split", "acceptance", "--frozen-grid-sha256", "0" * 64, "--frozen-acceptance-sha256", FROZEN_ACC_SHA256, "--out", str(out)]) == 2
    assert run_mod.main(["--data-dir", str(mini), "--split", "acceptance", "--frozen-grid-sha256", run_mod.grid_sha256(), "--frozen-acceptance-sha256", "f" * 64, "--out", str(out)]) == 2
    assert not out.exists() and "REFUSED" in capsys.readouterr().err


def test_a_missing_reference_file_is_NOT_AVAILABLE_and_no_substitute_is_looked_for(mini, tmp_path, capsys):
    (mini / "ne500" / "ne_10m_admin_0_countries.geojson").unlink()
    assert run_mod.main(["--data-dir", str(mini), "--split", "development", "--out", str(tmp_path / "o.json")]) == 2
    err = capsys.readouterr().err
    assert "NOT AVAILABLE" in err and "no substitute" in err and not (tmp_path / "o.json").exists()


def test_development_run_is_deterministic_read_only_and_reports_every_configuration(mini, tmp_path):
    before = digest(mini)
    o1, o2 = tmp_path / "1.json", tmp_path / "2.json"
    for o in (o1, o2):
        assert run_mod.main(["--data-dir", str(mini), "--split", "development", "--limit", "60", "--out", str(o)]) == 0
    assert o1.read_bytes() == o2.read_bytes() and digest(mini) == before
    rep = json.loads(o1.read_text())
    assert rep["split"] == "development" and rep["grid_sha256"] == run_mod.grid_sha256() and set(rep["input_sha256"]) and len(rep["runs"]) == 15
    assert {k.split("|")[1] for k in rep["runs"]} == set(run_mod.GRID) and {k.split("|")[0] for k in rep["runs"]} == {"A_legacy38+NE10", "B_NEadmin1+NE10", "C_legacy38+NE50"}
    assert len(rep["legacy_repairs"]["make_valid"]) == 1 and rep["legacy_repairs"]["make_valid"][0]["reason"].startswith("Self-intersection")        # the repair is reported, separately
    assert "resolution_NE10_vs_NE50 (L1 legacy, config C2)" in rep["sensitivity"] and "tolerance_C0_vs_C2 (A)" in rep["sensitivity"]
    json.dumps(rep, allow_nan=False)
    for block in rep["runs"].values():
        assert "ALL" in block and block["ALL"]["n_cases"] == 60


def test_acceptance_runs_once_the_frozen_hashes_match_and_only_on_acceptance_cases(mini, tmp_path):
    out = tmp_path / "acc.json"
    code = run_mod.main(["--data-dir", str(mini), "--split", "acceptance", "--frozen-grid-sha256", run_mod.grid_sha256(), "--frozen-acceptance-sha256", FROZEN_ACC_SHA256, "--limit", "40", "--no-sensitivity",
                         "--out", str(out)])
    assert code == 0
    rep = json.loads(out.read_text())
    assert rep["split"] == "acceptance" and rep["n_cases"] == 40 and rep["sensitivity"] == {}
    acc_ids = {r["id"] for r in rows() if r["split"] == "acceptance"}
    assert len(acc_ids) == 339 and run_mod.load_cases("acceptance") and {c["id"] for c in run_mod.load_cases("acceptance")} == acc_ids


def test_the_documented_cases_are_reported_apart_with_ground_truth_unknown_and_edition_sets():
    docs = run_mod.documented_cases()
    assert len(docs) == 23 and {c["independence"] for c in docs} == {"AUTHOR_EXPECTATION_GROUND_TRUTH_UNKNOWN"} and all(c["split"] == "development" for c in docs)
    waisai = next(c for c in docs if c["id"] == "doc-real-waisai")
    assert set(waisai["expected_provinces"]) == {"92", "96"}
    jay = next(c for c in docs if c["id"] == "doc-real-jayapura")
    assert set(jay["expected_provinces"]) == {"91", "93", "94", "95"}
    assert next(c for c in docs if c["id"] == "doc-real-ambon")["expected_provinces"] == ("81",)


@pytest.mark.parametrize("metres", [100.0, 500.0, 1000.0])
def test_the_perturbation_moves_a_point_by_the_stated_distance_deterministically(metres):
    for key, (la, lo) in (("a", (-5.77, 134.22)), ("b", (3.5, 100.0)), ("c", (0.4, 117.4))):
        la2, lo2 = run_mod.shift(la, lo, metres, key)
        assert vincenty_inverse_m(la, lo, la2, lo2) == pytest.approx(metres, rel=0.01)
        assert run_mod.shift(la, lo, metres, key) == (la2, lo2)
    assert math.isnan(run_mod.shift(float("nan"), 1.0, 500.0, "x")[0])                                             # invalid input stays invalid
    assert run_mod.shift(95.0, 1.0, 500.0, "x") == (95.0, 1.0)                                                     # out-of-range input is not "repaired" by a shift


@pytest.mark.skipif(not os.environ.get("FIREWORKS_GEO_REFDATA_DIR"), reason="opt-in: needs the offline reference files (never shipped)")
def test_optional_real_data_smoke(tmp_path):
    d = Path(os.environ["FIREWORKS_GEO_REFDATA_DIR"])
    assert run_mod.main(["--data-dir", str(d), "--split", "development", "--limit", "80", "--no-sensitivity", "--out", str(tmp_path / "r.json")]) == 0
