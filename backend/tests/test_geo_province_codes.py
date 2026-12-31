"""P3.2a province-code mapping. SYNTHETIC/PURE: no files, no database. The codes themselves are SECONDARY (see geo/province_codes.py); these tests pin the mapping's
behaviour and honesty, they cannot prove the codes official."""
import ast
import sys
import types
from pathlib import Path

import pytest

from app.control_points import EXPECTED_PROVINCES          # test-only cross-check against the 38 names the application already uses
from geo import province_codes as pc

OFFICIAL_38 = {
    "11": "Aceh", "12": "Sumatera Utara", "13": "Sumatera Barat", "14": "Riau", "15": "Jambi", "16": "Sumatera Selatan", "17": "Bengkulu", "18": "Lampung",
    "19": "Kepulauan Bangka Belitung", "21": "Kepulauan Riau", "31": "DKI Jakarta", "32": "Jawa Barat", "33": "Jawa Tengah", "34": "DI Yogyakarta", "35": "Jawa Timur",
    "36": "Banten", "51": "Bali", "52": "Nusa Tenggara Barat", "53": "Nusa Tenggara Timur", "61": "Kalimantan Barat", "62": "Kalimantan Tengah", "63": "Kalimantan Selatan",
    "64": "Kalimantan Timur", "65": "Kalimantan Utara", "71": "Sulawesi Utara", "72": "Sulawesi Tengah", "73": "Sulawesi Selatan", "74": "Sulawesi Tenggara", "75": "Gorontalo",
    "76": "Sulawesi Barat", "81": "Maluku", "82": "Maluku Utara", "91": "Papua", "92": "Papua Barat", "93": "Papua Selatan", "94": "Papua Tengah", "95": "Papua Pegunungan",
    "96": "Papua Barat Daya"}


def test_the_table_has_exactly_the_38_provinces_with_the_pinned_codes_and_spellings():
    assert {p.code: p.official_name for p in pc.PROVINCES} == OFFICIAL_38
    assert len(pc.PROVINCES) == 38 and len({p.code for p in pc.PROVINCES}) == 38


def test_the_papua_codes_that_the_legacy_boundary_file_got_wrong_are_the_distinct_official_ones():
    assert [pc.code_for(n) for n in ("Papua", "Papua Barat", "Papua Selatan", "Papua Tengah", "Papua Pegunungan", "Papua Barat Daya")] == ["91", "92", "93", "94", "95", "96"]


def test_every_name_the_application_uses_resolves_to_exactly_one_distinct_code():
    codes = []
    for n in sorted(EXPECTED_PROVINCES):
        r = pc.resolve_name(n)
        assert r.resolved and r.status in (pc.NAME_STATUS_EXACT, pc.NAME_STATUS_ALIAS), (n, r)
        codes.append(r.code)
    assert len(EXPECTED_PROVINCES) == 38 and len(set(codes)) == 38 and set(codes) == set(OFFICIAL_38)


def test_every_code_carries_source_edition_reference_date_and_an_honest_verification_status():
    for p in pc.PROVINCES:
        assert p.source_id and p.edition and p.reference_date
        assert p.verification_status == pc.VERIFICATION_SECONDARY
    assert pc.SOURCE_SECONDARY_2025["kind"] == "SECONDARY" and pc.SOURCE_SECONDARY_2025["read_in_this_work"] is False


def test_no_code_is_claimed_as_primary_verified_and_a_verification_checklist_exists():
    assert all(p.verification_status != pc.VERIFICATION_PRIMARY for p in pc.PROVINCES)
    assert set(pc.unverified_codes()) == set(OFFICIAL_38)
    assert len(pc.PRIMARY_VERIFICATION_REQUIRED) >= 4
    text = " ".join(pc.PRIMARY_VERIFICATION_REQUIRED)
    assert "93" in text and "primary" in text.lower()


@pytest.mark.parametrize("raw, expected", [
    ("  DKI   Jakarta ", "dki jakarta"), ("D.I. Yogyakarta", "d i yogyakarta"), ("Bangka-Belitung", "bangka belitung"), ("Provinsi Aceh", "aceh"),
    ("PROPINSI JAWA BARAT", "jawa barat"), ("Prov. Bali", "bali"), ("Yogyakarta\u00a0", "yogyakarta"), ("Jakarta", "jakarta"), ("Provinsi", "provinsi"), ("Pápuá", "papua")])
def test_normalisation_is_deterministic_and_explicit(raw, expected):
    assert pc.normalize_name(raw) == expected
    assert pc.normalize_name(pc.normalize_name(raw)) == pc.normalize_name(raw)          # idempotent


def test_normalisation_rejects_non_strings():
    for bad in (None, 5, b"x", ["Aceh"]):
        with pytest.raises(TypeError):
            pc.normalize_name(bad)


@pytest.mark.parametrize("name, status, code", [
    ("DKI Jakarta", pc.NAME_STATUS_EXACT, "31"), ("Jakarta", pc.NAME_STATUS_ALIAS, "31"), ("Jakarta Raya", pc.NAME_STATUS_ALIAS, "31"),
    ("Daerah Istimewa Yogyakarta", pc.NAME_STATUS_ALIAS, "34"), ("DI Yogyakarta", pc.NAME_STATUS_EXACT, "34"), ("D.I. Yogyakarta", pc.NAME_STATUS_ALIAS, "34"),
    ("Yogyakarta", pc.NAME_STATUS_ALIAS, "34"), ("Bangka-Belitung", pc.NAME_STATUS_ALIAS, "19"), ("kepulauan bangka belitung", pc.NAME_STATUS_EXACT, "19"),
    ("NTB", pc.NAME_STATUS_ALIAS, "52"), ("ntt", pc.NAME_STATUS_ALIAS, "53"), ("Sumatra Utara", pc.NAME_STATUS_ALIAS, "12"), ("PAPUA BARAT DAYA", pc.NAME_STATUS_EXACT, "96"),
    ("  papua   selatan ", pc.NAME_STATUS_EXACT, "93"), ("Provinsi Kepulauan Riau", pc.NAME_STATUS_EXACT, "21"), ("Nanggroe Aceh Darussalam", pc.NAME_STATUS_HISTORICAL, "11"),
    ("Irian Jaya Barat", pc.NAME_STATUS_HISTORICAL, "92")])
def test_variants_aliases_and_former_names_are_resolved_explicitly(name, status, code):
    r = pc.resolve_name(name)
    assert (r.status, r.code) == (status, code)
    if status == pc.NAME_STATUS_HISTORICAL:
        assert r.note


@pytest.mark.parametrize("name, candidates", [
    ("Nusa Tenggara", {"52", "53"}), ("Kalimantan", {"61", "62", "63", "64", "65"}), ("Sulawesi", {"71", "72", "73", "74", "75", "76"}), ("Sumatera", None), ("Jawa", None),
    ("Kepulauan", {"19", "21"}), ("Irian Jaya", {"91", "92", "93", "94", "95", "96"}), ("Tanah Papua", {"91", "92", "93", "94", "95", "96"})])
def test_ambiguous_names_return_ambiguous_with_all_candidates_and_never_a_single_code(name, candidates):
    r = pc.resolve_name(name)
    assert r.status == pc.NAME_STATUS_AMBIGUOUS and r.code is None and not r.resolved and len(r.candidates) >= 2
    assert pc.code_for(name) is None
    if candidates:
        assert set(r.candidates) == candidates


@pytest.mark.parametrize("bad", ["", "   ", "---", None, 12, ["Aceh"]])
def test_empty_or_non_string_names_are_invalid_input(bad):
    r = pc.resolve_name(bad)
    assert r.status == pc.NAME_STATUS_INVALID and r.code is None


@pytest.mark.parametrize("typo", ["Sumatra Utaraa", "Jawa Baratt", "Atlantis", "Papua Utara", "Kalimantan Tengahh", "Jakarta Selatan"])
def test_there_is_no_fuzzy_matching(typo):
    r = pc.resolve_name(typo)
    assert r.status == pc.NAME_STATUS_UNKNOWN and r.code is None


def test_aliases_never_collide_across_provinces_and_never_shadow_an_official_name():
    for alias, codes in pc._ALIAS_INDEX.items():
        assert len(codes) == 1, alias
        assert alias not in pc._OFFICIAL_INDEX or pc._OFFICIAL_INDEX[alias] in codes
        assert alias not in pc._AMBIGUOUS_INDEX
    assert not set(pc._AMBIGUOUS_INDEX) & set(pc._OFFICIAL_INDEX)
    assert len(pc._OFFICIAL_INDEX) == 38


def test_a_table_edit_that_creates_a_collision_fails_at_import_not_silently(monkeypatch):
    src = Path(pc.__file__).read_text(encoding="utf-8")
    bad = src.replace('("12", "Sumatera Utara", "Sumatera", ("sumatra utara", "sumut")),', '("12", "Sumatera Utara", "Sumatera", ("sumatra utara", "sumut", "jabar")),')
    assert bad != src
    mod = types.ModuleType("province_codes_mutant")
    monkeypatch.setitem(sys.modules, mod.__name__, mod)
    with pytest.raises(AssertionError):
        exec(compile(bad, "province_codes_mutant.py", "exec"), mod.__dict__)


def test_a_code_in_an_old_file_never_overrides_the_mapping():
    assert pc.check_legacy_code("Papua", "91")["status"] == "MATCH"
    for name, bad_code, right in (("Papua Selatan", "91", "93"), ("Papua Tengah", "91", "94"), ("Papua Pegunungan", "91", "95"), ("Papua Barat Daya", "92", "96")):
        r = pc.check_legacy_code(name, bad_code)
        assert r["status"] == "MISMATCH" and r["mapping_code"] == right
    assert pc.check_legacy_code("Nusa Tenggara", "52")["status"] == "UNRESOLVED_NAME"


def test_the_exported_table_is_sorted_complete_and_deterministic():
    t = pc.mapping_table()
    assert [r["code"] for r in t] == sorted(OFFICIAL_38) and t == pc.mapping_table()
    assert all(r["verification_status"] == "SECONDARY" for r in t)


def test_the_module_depends_on_the_standard_library_only():
    tree = ast.parse(Path(pc.__file__).read_text(encoding="utf-8"))
    mods = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert mods <= {"__future__", "re", "unicodedata", "dataclasses", "typing"}, mods
