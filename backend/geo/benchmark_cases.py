"""Benchmark case definitions. Two realms, never mixed in a result:
  SYNTHETIC   cases on the invented geography of geo/synthetic.py; ground truth is true BY CONSTRUCTION; they test the machinery, not the world.
  REAL_WORLD  documented P3.1 cases and a few more. EVERY ONE IS `ground_truth = UNKNOWN`: there is no independent survey behind them. What is recorded is the
              AUTHOR'S EXPECTATION (what a person who knows the place would expect), which is not ground truth; coordinates are tagged:
                REPOSITORY_CONTROL_POINT  from app/control_points.py (project-written, 2 decimals, about 1 km)
                P31_DOCUMENTED            from docs/TERRITORIAL_CLASSIFICATION_DESIGN.md section 12
                ESTIMATED                 typed from general knowledge for P3.2a; NOT surveyed; may sit on the water (P3.1 found 5 of 39 such coordinates outside Natural Earth land)
              None was adjusted after seeing a result. All real-world cases are `development` (they were seen in P3.1): there is NO real-world acceptance set yet.
Categories: inland, coastal, small_island, country_border, provincial_border, sea, outside_all_provinces, invalid_coordinates."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

CATEGORIES = ("inland", "coastal", "small_island", "country_border", "provincial_border", "sea", "outside_all_provinces", "invalid_coordinates")
EXPECTED_KINDS = ("IDN_LAND", "FOREIGN_LAND", "WATER", "INVALID")
MISS_CAUSES = ("coastline_generalisation", "inaccurate_coordinate", "island_resolution", "invalid_geometry", "crs_or_datum", "boundary_source", "land_mask_omits_island", "genuine_gap")


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    name: str
    category: str
    lat: object
    lon: object
    coordinate_status: str
    split: str                                   # 'development' | 'acceptance'
    realm: str                                   # 'SYNTHETIC' | 'REAL_WORLD'
    expected_kind: Optional[str]                 # IDN_LAND | FOREIGN_LAND | WATER | INVALID | None (= UNSCORED)
    expected_province_code: Optional[str] = None
    expected_country: Optional[str] = None
    ground_truth: str = "UNKNOWN"                # 'UNKNOWN' | 'SYNTHETIC_BY_CONSTRUCTION'
    p31_reference: str = ""
    possible_miss_causes: tuple = ()
    notes: str = ""

    def __post_init__(self):
        assert self.category in CATEGORIES, self.category
        assert self.split in ("development", "acceptance") and self.realm in ("SYNTHETIC", "REAL_WORLD")
        assert self.expected_kind is None or self.expected_kind in EXPECTED_KINDS
        assert all(c in MISS_CAUSES for c in self.possible_miss_causes)


_NAN = float("nan")
GEN = ("coastline_generalisation", "inaccurate_coordinate")
ISL = ("island_resolution", "land_mask_omits_island", "coastline_generalisation", "inaccurate_coordinate")

# (case_id, name, category, lat, lon, expected_kind, split, expected_province, expected_country, causes, notes)
SYN_CASES_SPEC = (
    # ---- development
    ("syn-d-inland-a", "inside SYN-A", "inland", 0.5, 110.3, "IDN_LAND", "development", "SYN-A", "IDN", (), ""),
    ("syn-d-inland-b", "inside SYN-B", "inland", 0.5, 111.6, "IDN_LAND", "development", "SYN-B", "IDN", (), ""),
    ("syn-d-coast-strip", "land strip 1.1 km south of SYN-A (Jayapura-like)", "coastal", -0.01, 110.5, "IDN_LAND", "development", "SYN-A", "IDN", GEN, "L1 miss, L2 land"),
    ("syn-d-coast-edge", "exactly on the north edge of SYN-A", "coastal", 1.0, 110.5, "IDN_LAND", "development", "SYN-A", "IDN", (), "boundary-inclusive containment"),
    ("syn-d-islet-far", "islet with no province polygon", "small_island", 0.5, 113.1, "IDN_LAND", "development", None, "IDN", ISL, "no polygon within any tolerance"),
    ("syn-d-island-4_9km", "island 4.9 km from SYN-A (Dobo-like)", "small_island", -0.049, 110.43, "IDN_LAND", "development", None, "IDN", ISL, "farther than the test t_land"),
    ("syn-d-border-near", "foreign land 2.8 km from IDN land", "country_border", 0.2, 112.025, "FOREIGN_LAND", "development", None, "ZZF", (), "within the test t_border"),
    ("syn-d-border-far", "foreign land 66 km from IDN land", "country_border", 0.2, 112.6, "FOREIGN_LAND", "development", None, "ZZF", (), ""),
    ("syn-d-province-over-foreign", "province polygon SYN-D lying over foreign land", "country_border", 0.55, 112.03, "FOREIGN_LAND", "development", None, "ZZF", ("boundary_source",), "L1 and L2 disagree"),
    ("syn-d-shared-edge", "exactly on the SYN-A / SYN-B shared edge", "provincial_border", 0.5, 111.0, "IDN_LAND", "development", "SYN-A", "IDN", (), "lowest code wins"),
    ("syn-d-open-sea", "open sea 200 km from any layer", "sea", 3.0, 111.0, "WATER", "development", None, None, (), ""),
    ("syn-d-shoreline", "sea 556 m off the land edge", "sea", 1.005, 110.5, "WATER", "development", None, None, GEN, "ambiguous by design within t_coast"),
    ("syn-d-outside-ocean", "far ocean outside all layers", "outside_all_provinces", -5.0, 100.0, "WATER", "development", None, None, (), ""),
    ("syn-d-outside-foreign", "foreign land far from IDN", "outside_all_provinces", 0.9, 112.9, "FOREIGN_LAND", "development", None, "ZZF", (), ""),
    ("syn-d-invalid-zero", "(0, 0)", "invalid_coordinates", 0.0, 0.0, "INVALID", "development", None, None, (), ""),
    ("syn-d-invalid-nan", "NaN latitude", "invalid_coordinates", _NAN, 110.0, "INVALID", "development", None, None, (), ""),
    # ---- acceptance (different points; never used to choose parameters)
    ("syn-a-inland", "inside SYN-B near its centre", "inland", 0.8, 111.9, "IDN_LAND", "acceptance", "SYN-B", "IDN", (), ""),
    ("syn-a-coast-strip", "land strip 1.7 km south of SYN-A", "coastal", -0.015, 110.9, "IDN_LAND", "acceptance", "SYN-A", "IDN", GEN, ""),
    ("syn-a-islet", "inside the invented islet", "small_island", 0.45, 113.15, "IDN_LAND", "acceptance", None, "IDN", ISL, ""),
    ("syn-a-border", "foreign land 3.3 km from IDN land", "country_border", 0.3, 112.03, "FOREIGN_LAND", "acceptance", None, "ZZF", (), "beyond the test t_border"),
    ("syn-a-shared-edge", "SYN-A / SYN-B shared edge, other latitude", "provincial_border", 0.9, 111.0, "IDN_LAND", "acceptance", "SYN-A", "IDN", (), ""),
    ("syn-a-sea", "open sea", "sea", 3.5, 112.0, "WATER", "acceptance", None, None, (), ""),
    ("syn-a-outside", "far ocean", "outside_all_provinces", -8.0, 118.0, "WATER", "acceptance", None, None, (), ""),
    ("syn-a-invalid-latitude", "latitude 91", "invalid_coordinates", 91.0, 110.0, "INVALID", "acceptance", None, None, (), ""),
)

_R = "REAL_WORLD"
_CP, _P31, _EST = "REPOSITORY_CONTROL_POINT", "P31_DOCUMENTED", "ESTIMATED"
# (case_id, name, category, lat, lon, coordinate_status, expected_kind, expected_province, expected_country, p31_reference, causes, notes)
_REAL = (
    ("real-palangka-raya", "Palangka Raya", "inland", -2.21, 113.92, _CP, "IDN_LAND", "62", "IDN", "control point: correct in strict mode", (), ""),
    ("real-wamena", "Wamena", "inland", -4.10, 138.95, _CP, "IDN_LAND", "95", "IDN", "control point: correct in strict mode", (), ""),
    ("real-pekanbaru", "Pekanbaru", "inland", 0.51, 101.45, _CP, "IDN_LAND", "14", "IDN", "control point: correct in strict mode", (), ""),
    ("real-jayapura", "Jayapura", "coastal", -2.53, 140.72, _CP, "IDN_LAND", "91", "IDN", "unmatched in strict mode, 2.4 km from the Papua polygon", GEN, "design edge case"),
    ("real-ambon", "Ambon", "coastal", -3.70, 128.18, _CP, "IDN_LAND", "81", "IDN", "unmatched in strict mode, 0.1 km from the Maluku polygon", GEN, "design edge case"),
    ("real-bengkulu", "Bengkulu", "coastal", -3.80, 102.26, _CP, "IDN_LAND", "17", "IDN", "unmatched in strict mode, 0.4 km from the Bengkulu polygon", GEN, ""),
    ("real-sumbawa-besar", "Sumbawa Besar", "coastal", -8.49, 117.42, _EST, "IDN_LAND", "52", "IDN", "Sumbawa towns attributed correctly; 123 coastal observations were on land outside the polygon", GEN, "Sumbawa"),
    ("real-dobo", "Dobo (Aru Islands)", "small_island", -5.77, 134.22, _P31, "IDN_LAND", "81", "IDN", "4.9 km from the polygon", ISL, "design edge case; the self-intersection in Maluku is NOT the cause (P3.1)"),
    ("real-waisai", "Waisai (Raja Ampat)", "small_island", -0.43, 130.83, _EST, "IDN_LAND", "96", "IDN", "3.5 km from the polygon", ISL, ""),
    ("real-wangi-wangi", "Wangi-Wangi (Wakatobi)", "small_island", -5.32, 123.54, _EST, "IDN_LAND", "74", "IDN", "3.9 km; P3.1: outside Natural Earth land, cause not adjudicable", ISL, ""),
    ("real-tual", "Tual (Kei)", "small_island", -5.64, 132.75, _EST, "IDN_LAND", "81", "IDN", "2.1 km from the polygon", ISL, ""),
    ("real-namlea", "Namlea (Buru)", "small_island", -3.26, 127.09, _EST, "IDN_LAND", "81", "IDN", "1.7 km from the polygon", ISL, ""),
    ("real-benteng-selayar", "Benteng (Selayar)", "small_island", -6.11, 120.46, _EST, "IDN_LAND", "73", "IDN", "about 0 km (on the boundary); outside Natural Earth land", ISL, ""),
    ("real-atambua", "Atambua (Indonesian side, Timor)", "country_border", -9.10, 124.89, _EST, "IDN_LAND", "53", "IDN", "Timor towns fine", GEN, "near Timor-Leste"),
    ("real-batugade-tls", "Batugade (Timor-Leste side)", "country_border", -8.93, 125.09, _EST, "FOREIGN_LAND", None, "TLS", "14 Timor-Leste-land observations within 3 km of an Indonesian polygon", ("inaccurate_coordinate", "coastline_generalisation"), "near Indonesia"),
    ("real-dili-tls", "Dili (Timor-Leste)", "country_border", -8.56, 125.57, _EST, "FOREIGN_LAND", None, "TLS", "foreign land, correctly unattributed", (), ""),
    ("real-vanimo-png", "Vanimo area (Papua New Guinea, lon 141.3)", "country_border", -2.69, 141.30, _EST, "FOREIGN_LAND", None, "PNG", "20 PNG-land observations within 3 km of an Indonesian polygon", ("inaccurate_coordinate", "coastline_generalisation"), "near Indonesia"),
    ("real-banda-sea", "Banda Sea", "sea", -6.0, 128.0, _CP, "WATER", None, None, "control point (open sea)", (), ""),
    ("real-indian-ocean", "Indian Ocean", "sea", -12.0, 105.0, _CP, "WATER", None, None, "control point (open sea)", (), ""),
    ("real-pacific", "Pacific", "sea", 3.0, 135.0, _CP, "WATER", None, None, "control point (open sea)", (), ""),
    ("real-arafura-cluster", "Arafura Sea, NOAA-20 25 Oct cluster", "outside_all_provinces", -9.5, 134.3, _P31, "WATER", None, None,
     "outside every polygon; 91.7% of the cluster rows on no Natural Earth land", ("land_mask_omits_island",), "no claim that it is a real fire; no jurisdiction claim"),
    ("real-invalid-zero", "(0, 0)", "invalid_coordinates", 0.0, 0.0, "INVALID_BY_DESIGN", "INVALID", None, None, "design edge case", (), ""),
    ("real-invalid-nan", "NaN longitude", "invalid_coordinates", 0.5, _NAN, "INVALID_BY_DESIGN", "INVALID", None, None, "design edge case", (), ""),
)
# provincial_border has NO real-world case: no coordinate of a shared province edge is documented in P3.1 and none was invented here. Needs an independent source (UNKNOWN).
REAL_WORLD_CATEGORY_GAPS = {"provincial_border": "no documented real coordinate of a shared province boundary; requires an independent reference"}


def _causes(status: str, causes: tuple) -> tuple:
    """An ESTIMATED coordinate can itself be the cause of a miss: that possibility is always listed (never removed, never decided)."""
    return causes + (("inaccurate_coordinate",) if status == _EST and "inaccurate_coordinate" not in causes else ())


def real_world_cases() -> list:
    return [BenchmarkCase(case_id=r[0], name=r[1], category=r[2], lat=r[3], lon=r[4], coordinate_status=r[5], split="development", realm=_R, expected_kind=r[6],
                          expected_province_code=r[7], expected_country=r[8], ground_truth="UNKNOWN", p31_reference=r[9], possible_miss_causes=_causes(r[5], r[10]), notes=r[11]) for r in _REAL]
