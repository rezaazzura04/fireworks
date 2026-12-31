"""P2.1 / P3.1 documentation guards. ORIGIN: added in the P2.1 round. HERMETIC: only reads shipped documents (skipped when docs/ is not shipped).
They cannot prove a document is TRUE; they pin the commitments the documents make (corrections applied, UNKNOWN stays UNKNOWN, no unverified dataset recommended for bundling,
design-only status) so that an edit cannot quietly drop them."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"


def doc(name):
    p = DOCS / name
    if not p.exists():
        pytest.skip(f"docs/{name} not shipped in this archive")
    return p.read_text(encoding="utf-8")


# ---------------- P2.1 corrections to the NOAA-20 audit ----------------
def test_audit_no_longer_calls_high_confidence_and_the_367_k_group_identical():
    t = doc("NOAA20_SOURCE_QUALITY_AUDIT.md")
    for bad in ("same set of rows", "perfect association", "are the same set", "100% of the 367"):
        assert bad not in t, bad
    assert "10,017" in t and "10,026" in t and "nine" in t
    assert re.search(r"nine are not high", t) and "not identical" in t and "subset" in t
    assert "99.91%" in t


def test_audit_states_what_the_aggregate_match_does_and_does_not_establish():
    t = doc("NOAA20_SOURCE_QUALITY_AUDIT.md")
    assert "Row-level equivalence" in t and "UNVERIFIED" in t and "request window" in t.lower()
    for bad in ("and nothing else", "describe the same observations"):
        assert bad not in t, bad
    assert "consistent with" in t


def test_audit_documents_its_own_corrections_and_the_snapshot_limits():
    t = doc("NOAA20_SOURCE_QUALITY_AUDIT.md")
    assert "corrected 2026-10-31 (P2.1)" in t and "Corrections made in P2.1" in t
    assert "-wal" in t and "do not copy `fire.db` by hand" in t.lower().replace("**not**", "not") or "Do **not** copy `fire.db` by hand" in t


# ---------------- P3.1 evaluation ----------------
def test_evaluation_has_the_fourteen_required_sections_and_stays_a_decision_document():
    t = doc("GEOGRAPHIC_DATA_SOURCE_EVALUATION.md")
    heads = re.findall(r"^## (\d+)\. ", t, re.M)
    assert [int(h) for h in heads] == list(range(0, 15)), heads
    assert "Decision document only" in t and "no boundary dataset was added" in t


def test_evaluation_never_recommends_bundling_an_uncleared_dataset_and_keeps_unknown_licences_unknown():
    t = doc("GEOGRAPHIC_DATA_SOURCE_EVALUATION.md")
    assert "No dataset was found that is at the same time" in t
    assert "Do not bundle any province boundary file now" in t or "**Do not bundle any province boundary file now.**" in t
    assert t.count("UNKNOWN") >= 20
    assert "treated as **not redistributable**" in t
    assert re.search(r"BIG province layer \| \*\*UNKNOWN", t) and "GADM | **No**" in t and "Natural Earth (admin-0 / land) | **Yes**" in t


def test_evaluation_records_the_official_sources_it_relied_on():
    t = doc("GEOGRAPHIC_DATA_SOURCE_EVALUATION.md")
    for url in ("https://gadm.org/license.html", "https://peraturan.go.id/files/ps11-2021.pdf", "https://www.naturalearthdata.com/about/terms-of-use/", "https://www.geoboundaries.org/",
                "https://github.com/cahyadsn/wilayah", "https://www.bps.go.id/assets/term-of-use"):
        assert url in t, url
    assert "redistribution or commercial use is not allowed without prior permission" in t
    assert "http://" not in t


def test_evaluation_keeps_the_measured_claims_that_the_design_relies_on():
    t = doc("GEOGRAPHIC_DATA_SOURCE_EVALUATION.md")
    for needle in ("38/41", "0 wrong", "Jayapura", "Ambon", "Bengkulu", "90% are within 3 km", "33", "Papua Selatan 93", "not ground truth", "does not explain any miss"):
        assert needle in t, needle
    assert "outside every province polygon" in t and "must not be read as" in t


# ---------------- P3.2 design ----------------
def test_territorial_design_defines_every_class_and_never_derives_maritime_jurisdiction_from_provinces():
    t = doc("TERRITORIAL_CLASSIFICATION_DESIGN.md")
    for cls in ("IN_PROVINCE", "IDN_LAND_NEAR_PROVINCE", "IDN_LAND_UNASSIGNED", "FOREIGN_LAND", "WATER_UNSPECIFIED", "COASTAL_AMBIGUOUS", "UNKNOWN"):
        assert f"`{cls}`" in t, cls
        assert t.count(cls) >= 3, cls
    assert "Design only" in t and "no migration" in t.lower()
    assert "Nothing in this design derives L3 or L4 from L1" in t and "no inference" in t
    for layer in ("L1 administrative province polygons", "L2 land / national territory polygons", "L3 maritime jurisdiction polygons", "L4 water-body / coastline mask"):
        assert layer in t, layer


def test_territorial_design_makes_tolerance_conditional_and_parameters_unadopted():
    t = doc("TERRITORIAL_CLASSIFICATION_DESIGN.md")
    assert "Tolerance is conditional, never flat" in t and "flat** 3 km snap" in t
    assert "to be validated against an independent benchmark" in t and "not adopted" in t
    for needle in ("geodesic", "boundary-inclusive", "lower official code", "UNKNOWN(invalid_coordinates)", "(0, 0)"):
        assert needle in t, needle


def test_territorial_design_does_not_ship_or_claim_a_migration():
    t = doc("TERRITORIAL_CLASSIFICATION_DESIGN.md")
    assert "no migration" in t.lower() and "illustrative; no migration was created" in t


# ---------------- observation quality design ----------------
def test_quality_design_keeps_the_hard_guarantees():
    t = doc("OBSERVATION_QUALITY_DESIGN.md")
    assert "Design only" in t and "no migration was created" in t
    for needle in ("never overwritten", "Never delete", "append-only", "revocation", "automated", "human", "rule_version", "evidence_json",
                   "observation_raw_extra", "scan_km", "track_km", "product_version", "quality_assessment_event", "screen_profile", "The default profile is **empty**"):
        assert needle in t or needle.lower() in t.lower(), needle


def test_quality_design_keeps_raw_and_screened_kpis_separate_and_warns_against_a_count_only_rule():
    t = doc("OBSERVATION_QUALITY_DESIGN.md")
    assert "Raw KPIs and quality-screened KPIs are separate products" in t and "screened = raw until a profile has been validated" in t
    assert "four other minutes" in t and "not** like the NOAA-20 minutes" in t
    assert "illustrations of impact" in t and "every KPI equals the raw value" in t
    assert "false detection" in t and "explicitly *not* done" in t


def test_quality_design_numbers_agree_with_the_audit():
    q, a = doc("OBSERVATION_QUALITY_DESIGN.md"), doc("NOAA20_SOURCE_QUALITY_AUDIT.md")
    for number in ("10,936", "8,111", "2,825"):
        assert number in q and number in a, number


# ---------------- discoverability ----------------
def test_readme_lists_the_design_documents_and_states_nothing_is_implemented():
    r = (ROOT / "README.md").read_text()
    for name in ("GEOGRAPHIC_DATA_SOURCE_EVALUATION.md", "TERRITORIAL_CLASSIFICATION_DESIGN.md", "OBSERVATION_QUALITY_DESIGN.md", "NOAA20_SOURCE_QUALITY_AUDIT.md"):
        assert name in r, name
    assert "nothing here is implemented" in r and "no boundary file is bundled" in r
