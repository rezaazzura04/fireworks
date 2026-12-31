"""Province name -> Kemendagri code mapping (38 provinces). NOTHING in this module is read from a boundary file.

VERIFICATION STATUS (read this before relying on a code):
  * Every code below is SECONDARY: it was cross-checked in P3.1 against third-party mirrors of the Kemendagri tables (github.com/cahyadsn/wilayah),
    NOT against the primary decree. The primary document (Kepmendagri 300.2.2-2138/2025 as amended by 300.2.2-2430/2025) has NOT been read page by page
    in this work: `PRIMARY_VERIFICATION_REQUIRED` lists exactly what is still to be checked. No code is labelled PRIMARY_VERIFIED.
  * Names that cannot be resolved to exactly one province are returned as AMBIGUOUS (with all candidates), never forced to one.
  * `normalize_name` is deterministic: NFKD without combining marks, casefold, every run of non-alphanumeric characters becomes one space, a leading
    'provinsi' / 'propinsi' / 'prov' is dropped.
Dependencies: standard library only."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

MAPPING_VERSION = "province-codes-p3.2a-1"

SOURCE_SECONDARY_2025 = {
    "id": "KEPMENDAGRI_300.2.2-2138_2025_AS_AMENDED_BY_2430_2025__SECONDARY_MIRROR",
    "kind": "SECONDARY",
    "document": "Keputusan Menteri Dalam Negeri 300.2.2-2138 Tahun 2025 (Pemberian dan Pemutakhiran Kode, Data Wilayah Administrasi Pemerintahan, dan Pulau), "
                "amended by 300.2.2-2430 Tahun 2025",
    "edition": "300.2.2-2138/2025 as amended by 300.2.2-2430/2025",
    "reference_date": "2025-06-23",          # effective/publication date of the AMENDING decree 2430/2025, as stated by a third-party regulation database (SECONDARY)
    "reference_date_note": "date of 300.2.2-2430/2025 per a third-party regulation database; the date of 2138/2025 itself is UNKNOWN here",
    "mirrors": ("https://github.com/cahyadsn/wilayah",),
    "read_in_this_work": False,              # the table rows were compared in P3.1 (see docs/GEOGRAPHIC_DATA_SOURCE_EVALUATION.md section 6), not re-read in P3.2a
}
SOURCE_SUPERSEDED_2022 = {
    "id": "KEPMENDAGRI_100.1.1-6117_2022__SUPERSEDED",
    "kind": "SECONDARY",
    "document": "Keputusan Menteri Dalam Negeri 100.1.1-6117 Tahun 2022",
    "edition": "100.1.1-6117/2022",
    "reference_date": None,
    "note": "reported (third-party) as revoked by 300.2.2-2138/2025; listed only so that a code-edition field has somewhere to point",
    "read_in_this_work": False,
}

PRIMARY_VERIFICATION_REQUIRED = (
    "Obtain the primary text of Kepmendagri 300.2.2-2138/2025 and of 300.2.2-2430/2025 (Kemendagri / JDIH) and compare, for each of the 38 provinces, the two-digit code and the official spelling of the name.",
    "Confirm whether 300.2.2-2430/2025 changed any PROVINCE-level code or name (it is reported to amend the annex tables, island recapitulation and the Aceh/Sumatera Utara island data; its effect on province codes is UNKNOWN here).",
    "Confirm the official spelling for Yogyakarta ('DI Yogyakarta' vs 'Daerah Istimewa Yogyakarta') and Jakarta ('DKI Jakarta' vs the 'Daerah Khusus Jakarta' naming of UU 2/2024 and whether it is in force).",
    "Confirm codes 93 / 94 / 95 / 96 (Papua Selatan / Papua Tengah / Papua Pegunungan / Papua Barat Daya) in the primary text; 96 was cross-checked in P3.1 against a SECONDARY list only.",
    "Record the date of 300.2.2-2138/2025 itself (UNKNOWN here).",
)

VERIFICATION_SECONDARY = "SECONDARY"
VERIFICATION_PRIMARY = "PRIMARY_VERIFIED"      # no entry has this status in P3.2a
VERIFICATION_UNVERIFIED = "UNVERIFIED"

# code, official-spelling (as the secondary mirror of the 2025 edition gives it), island group, aliases (normalised on load)
_TABLE = (
    ("11", "Aceh", "Sumatera", ("nanggroe aceh darussalam", "daerah istimewa aceh", "aceh darussalam", "nad")),
    ("12", "Sumatera Utara", "Sumatera", ("sumatra utara", "sumut")),
    ("13", "Sumatera Barat", "Sumatera", ("sumatra barat", "sumbar")),
    ("14", "Riau", "Sumatera", ()),
    ("15", "Jambi", "Sumatera", ()),
    ("16", "Sumatera Selatan", "Sumatera", ("sumatra selatan", "sumsel")),
    ("17", "Bengkulu", "Sumatera", ()),
    ("18", "Lampung", "Sumatera", ()),
    ("19", "Kepulauan Bangka Belitung", "Sumatera", ("bangka belitung", "bangka-belitung", "babel", "kep bangka belitung", "kepulauan bangka-belitung")),
    ("21", "Kepulauan Riau", "Sumatera", ("kepri", "kep riau")),
    ("31", "DKI Jakarta", "Jawa", ("jakarta", "jakarta raya", "daerah khusus ibukota jakarta", "daerah khusus ibu kota jakarta", "dki",
                                   "daerah khusus jakarta", "dkj")),
    ("32", "Jawa Barat", "Jawa", ("jabar",)),
    ("33", "Jawa Tengah", "Jawa", ("jateng",)),
    ("34", "DI Yogyakarta", "Jawa", ("daerah istimewa yogyakarta", "d.i. yogyakarta", "yogyakarta", "yogya", "jogja", "jogjakarta", "diy")),
    ("35", "Jawa Timur", "Jawa", ("jatim",)),
    ("36", "Banten", "Jawa", ()),
    ("51", "Bali", "Bali dan Nusa Tenggara", ()),
    ("52", "Nusa Tenggara Barat", "Bali dan Nusa Tenggara", ("ntb",)),
    ("53", "Nusa Tenggara Timur", "Bali dan Nusa Tenggara", ("ntt",)),
    ("61", "Kalimantan Barat", "Kalimantan", ("kalbar",)),
    ("62", "Kalimantan Tengah", "Kalimantan", ("kalteng",)),
    ("63", "Kalimantan Selatan", "Kalimantan", ("kalsel",)),
    ("64", "Kalimantan Timur", "Kalimantan", ("kaltim",)),
    ("65", "Kalimantan Utara", "Kalimantan", ("kaltara",)),
    ("71", "Sulawesi Utara", "Sulawesi", ("sulut",)),
    ("72", "Sulawesi Tengah", "Sulawesi", ("sulteng",)),
    ("73", "Sulawesi Selatan", "Sulawesi", ("sulsel",)),
    ("74", "Sulawesi Tenggara", "Sulawesi", ("sultra",)),
    ("75", "Gorontalo", "Sulawesi", ()),
    ("76", "Sulawesi Barat", "Sulawesi", ("sulbar",)),
    ("81", "Maluku", "Maluku", ()),
    ("82", "Maluku Utara", "Maluku", ("malut",)),
    ("91", "Papua", "Papua", ()),
    ("92", "Papua Barat", "Papua", ()),
    ("93", "Papua Selatan", "Papua", ()),
    ("94", "Papua Tengah", "Papua", ()),
    ("95", "Papua Pegunungan", "Papua", ("papua pegunungan tengah",)),
    ("96", "Papua Barat Daya", "Papua", ()),
)

# Former names that point to exactly ONE current province. They are returned with status HISTORICAL (never EXACT) and a note.
_HISTORICAL = {
    "nanggroe aceh darussalam": "former name of Aceh (date of the rename NOT VERIFIED)",
    "daerah istimewa aceh": "former name of Aceh (date of the rename NOT VERIFIED)",
    "aceh darussalam": "former name of Aceh (date of the rename NOT VERIFIED)",
    "nad": "former abbreviation of Nanggroe Aceh Darussalam",
    "irian jaya barat": "former name of Papua Barat (date of the rename NOT VERIFIED)",
    "daerah khusus jakarta": "name used by UU 2/2024; whether it replaces 'DKI Jakarta' in the Kepmendagri tables is NOT VERIFIED",
    "dkj": "abbreviation of 'Daerah Khusus Jakarta' (see above); NOT VERIFIED",
}
_HISTORICAL_EXTRA_ALIASES = {"irian jaya barat": "92"}

# Names that stand for SEVERAL provinces: always AMBIGUOUS (candidates listed), never forced.
_AMBIGUOUS = {
    "nusa tenggara": (("52", "53"), "region name: Nusa Tenggara Barat or Nusa Tenggara Timur"),
    "kalimantan": (("61", "62", "63", "64", "65"), "island name: five provinces"),
    "sulawesi": (("71", "72", "73", "74", "75", "76"), "island name: six provinces"),
    "sumatera": (("11", "12", "13", "14", "15", "16", "17", "18", "19", "21"), "island name: ten provinces"),
    "sumatra": (("11", "12", "13", "14", "15", "16", "17", "18", "19", "21"), "island name: ten provinces"),
    "jawa": (("31", "32", "33", "34", "35", "36"), "island name: six provinces"),
    "java": (("31", "32", "33", "34", "35", "36"), "island name: six provinces"),
    "kepulauan": (("19", "21"), "prefix shared by Kepulauan Bangka Belitung and Kepulauan Riau"),
    "irian jaya": (("91", "92", "93", "94", "95", "96"), "former name of the whole western half of New Guinea: every current Papua province"),
    "irian barat": (("91", "92", "93", "94", "95", "96"), "former name of the whole western half of New Guinea: every current Papua province"),
    "tanah papua": (("91", "92", "93", "94", "95", "96"), "region name: every current Papua province"),
    "pulau papua": (("91", "92", "93", "94", "95", "96"), "island name: every current Papua province"),
}

NAME_STATUS_EXACT = "EXACT_OFFICIAL"
NAME_STATUS_ALIAS = "ALIAS"
NAME_STATUS_HISTORICAL = "HISTORICAL"
NAME_STATUS_AMBIGUOUS = "AMBIGUOUS"
NAME_STATUS_UNKNOWN = "UNKNOWN"
NAME_STATUS_INVALID = "INVALID_INPUT"


def normalize_name(raw: str) -> str:
    """Deterministic normal form of a province name (see module docstring). Raises TypeError for a non-string."""
    if not isinstance(raw, str):
        raise TypeError("province name must be a str")
    s = unicodedata.normalize("NFKD", raw)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())
    for prefix in ("provinsi ", "propinsi ", "prov "):
        if s.startswith(prefix) and len(s) > len(prefix):
            s = s[len(prefix):]
            break
    return s


@dataclass(frozen=True)
class Province:
    code: str
    official_name: str
    island_group: str
    verification_status: str
    source_id: str
    edition: str
    reference_date: Optional[str]


@dataclass(frozen=True)
class Resolution:
    query: object
    normalized: Optional[str]
    status: str                      # EXACT_OFFICIAL | ALIAS | HISTORICAL | AMBIGUOUS | UNKNOWN | INVALID_INPUT
    code: Optional[str]              # set ONLY when exactly one province matches
    candidates: tuple
    verification_status: Optional[str]
    source_id: Optional[str]
    edition: Optional[str]
    note: str = ""

    @property
    def resolved(self) -> bool:
        return self.code is not None

    def to_dict(self) -> dict:
        return {"query": self.query if isinstance(self.query, str) else repr(self.query), "normalized": self.normalized, "status": self.status, "code": self.code,
                "candidates": list(self.candidates), "verification_status": self.verification_status, "source_id": self.source_id, "edition": self.edition, "note": self.note}


PROVINCES: tuple = tuple(
    Province(code, name, group, VERIFICATION_SECONDARY, SOURCE_SECONDARY_2025["id"], SOURCE_SECONDARY_2025["edition"], SOURCE_SECONDARY_2025["reference_date"])
    for code, name, group, _a in _TABLE)
BY_CODE = {p.code: p for p in PROVINCES}

_OFFICIAL_INDEX: dict[str, str] = {}
_ALIAS_INDEX: dict[str, set] = {}
for _code, _name, _g, _aliases in _TABLE:
    _n = normalize_name(_name)
    if _n in _OFFICIAL_INDEX:
        raise AssertionError(f"duplicate official name {_n!r}")
    _OFFICIAL_INDEX[_n] = _code
    for _a in _aliases:
        _ALIAS_INDEX.setdefault(normalize_name(_a), set()).add(_code)
for _a, _c in _HISTORICAL_EXTRA_ALIASES.items():
    _ALIAS_INDEX.setdefault(_a, set()).add(_c)
_AMBIGUOUS_INDEX = {normalize_name(k): v for k, v in _AMBIGUOUS.items()}

# Load-time self-checks: a table edit that creates a silent collision fails at import, not in production.
assert len(PROVINCES) == 38 and len({p.code for p in PROVINCES}) == 38
for _a, _cs in _ALIAS_INDEX.items():
    assert len(_cs) == 1, f"alias {_a!r} maps to several provinces {_cs}: declare it in _AMBIGUOUS instead"
    assert _a not in _OFFICIAL_INDEX or _OFFICIAL_INDEX[_a] in _cs, f"alias {_a!r} collides with another province's official name"
    assert _a not in _AMBIGUOUS_INDEX, f"{_a!r} is both an alias and ambiguous"
for _a in _AMBIGUOUS_INDEX:
    assert _a not in _OFFICIAL_INDEX, f"{_a!r} is both an official name and ambiguous"


def _meta(code: str):
    p = BY_CODE[code]
    return p.verification_status, p.source_id, p.edition


def resolve_name(name) -> Resolution:
    """Map a name to a province. Order: official name, historical, alias, ambiguous, unknown. Never guesses (no fuzzy matching)."""
    if not isinstance(name, str) or not name.strip():
        return Resolution(name, None, NAME_STATUS_INVALID, None, (), None, None, None, "empty or non-string name")
    n = normalize_name(name)
    if not n:
        return Resolution(name, n, NAME_STATUS_INVALID, None, (), None, None, None, "no alphanumeric characters")
    if n in _AMBIGUOUS_INDEX:
        cands, note = _AMBIGUOUS_INDEX[n]
        return Resolution(name, n, NAME_STATUS_AMBIGUOUS, None, tuple(sorted(cands)), None, None, None, note)
    if n in _OFFICIAL_INDEX:
        c = _OFFICIAL_INDEX[n]
        return Resolution(name, n, NAME_STATUS_EXACT, c, (c,), *_meta(c), "")
    if n in _ALIAS_INDEX:
        (c,) = _ALIAS_INDEX[n]
        if n in _HISTORICAL:
            return Resolution(name, n, NAME_STATUS_HISTORICAL, c, (c,), *_meta(c), _HISTORICAL[n])
        return Resolution(name, n, NAME_STATUS_ALIAS, c, (c,), *_meta(c), "")
    return Resolution(name, n, NAME_STATUS_UNKNOWN, None, (), None, None, None, "no entry; no fuzzy matching is performed")


def code_for(name) -> Optional[str]:
    """The code only when the name resolves to exactly one province; otherwise None (ambiguous / unknown / invalid)."""
    return resolve_name(name).code


def get_province(code: str) -> Optional[Province]:
    return BY_CODE.get(code)


def unverified_codes() -> tuple:
    """Codes whose verification status is not PRIMARY_VERIFIED: in P3.2a that is all 38."""
    return tuple(p.code for p in PROVINCES if p.verification_status != VERIFICATION_PRIMARY)


def check_legacy_code(name, file_code) -> dict:
    """Compare a code taken from an OLD boundary file (e.g. KODE_PROV) with the mapping WITHOUT trusting the file: the mapping decides.
    Returns {'status': 'MATCH'|'MISMATCH'|'UNRESOLVED_NAME', ...}. Used to report, never to repair."""
    r = resolve_name(name)
    if not r.resolved:
        return {"status": "UNRESOLVED_NAME", "name_status": r.status, "file_code": file_code, "mapping_code": None}
    ok = str(file_code).strip() == r.code
    return {"status": "MATCH" if ok else "MISMATCH", "name_status": r.status, "file_code": file_code, "mapping_code": r.code, "verification_status": r.verification_status}


def mapping_table() -> list:
    """Deterministic export of the table (for the docs and for tests): one dict per province, sorted by code."""
    return [{"code": p.code, "official_name": p.official_name, "island_group": p.island_group, "verification_status": p.verification_status,
             "source_id": p.source_id, "edition": p.edition, "reference_date": p.reference_date} for p in sorted(PROVINCES, key=lambda x: x.code)]
