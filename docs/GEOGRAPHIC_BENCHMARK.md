# Geographic benchmark (P3.2a)

Modules: `backend/geo/benchmark.py`, `benchmark_cases.py`, `synthetic.py`; command line `backend/scripts/geo_benchmark.py`. Written 2026-11-02. **This document reports no real-world result and does not claim real-world geographic accuracy.** No real boundary or land layer is shipped, so the real-world case table below has **never been run** in this repository.

## 1. Two realms, never merged
| Realm | Cases | Ground truth | What a run can say |
|---|---|---|---|
| `SYNTHETIC` | 24 (16 development, 8 acceptance) on an invented geography (`geo/synthetic.py`) | true **by construction** | that the engine and the benchmark machinery behave as designed. Nothing about any real file or place |
| `REAL_WORLD` | 23 (all development) | **`UNKNOWN` for every case** | numbers are *against the author's expectation*, not accuracy against an independent reference. **No result exists yet** (needs the user's layers) |

`evaluate()` refuses to put both realms in one report.

## 2. Case definition
`BenchmarkCase`: id, name, category, `lat`, `lon`, `coordinate_status`, `split`, `realm`, `expected_kind` (`IDN_LAND`, `FOREIGN_LAND`, `WATER`, `INVALID`, or none = unscored), `expected_province_code`, `expected_country`, `ground_truth`, `p31_reference`, `possible_miss_causes`, `notes`.
Categories (all required): `inland`, `coastal`, `small_island`, `country_border`, `provincial_border`, `sea`, `outside_all_provinces`, `invalid_coordinates`.
Coordinate status: `REPOSITORY_CONTROL_POINT` (from `app/control_points.py`, 2 decimals, about 1 km), `P31_DOCUMENTED` (from the P3.1 design document), **`ESTIMATED`** (typed from general knowledge for P3.2a, not surveyed, may sit on water; P3.1 found 5 of 39 such coordinates outside Natural Earth land), `SYNTHETIC`, `INVALID_BY_DESIGN`.
**No coordinate was adjusted after any result**; the real-world table is pinned by a hash in `tests/test_geo_benchmark.py`, and the repository / documented coordinates are asserted equal to their sources.

## 3. How a result is judged
A class *claims* a kind: `IN_PROVINCE`, `IDN_LAND_NEAR_PROVINCE`, `IDN_LAND_UNASSIGNED` claim `IDN_LAND`; `FOREIGN_LAND` claims foreign land; `WATER_UNSPECIFIED` claims water; `COASTAL_AMBIGUOUS` and `UNKNOWN` **abstain**.
| Outcome | Meaning |
|---|---|
| `CONSISTENT` | the claim equals the expected kind (for `INVALID`: `UNKNOWN(invalid_coordinates)`) |
| `ABSTAIN` | ambiguous / unknown: neither correct nor wrong, counted apart |
| `FALSE_INDONESIAN` | claims Indonesian land where foreign land, water or an invalid coordinate was expected |
| `FALSE_FOREIGN` | claims foreign land where Indonesian land was expected |
| `FALSE_WATER` | claims water where land was expected |
| `false_province` (separate counter) | a province code was assigned and differs from the expected one, or was assigned where no province was expected |
| `UNSCORED` | no expectation |
The headline is the false-assignment counters by type, **not an overall accuracy**. A non-consistent case lists its `possible_miss_causes` as *possible* with `cause_status: UNKNOWN`; the benchmark never infers the cause. Cause vocabulary: coastline generalisation, inaccurate coordinate, island resolution, invalid geometry, CRS or datum, boundary source, land mask omits island, genuine gap.

## 4. Protocol: development versus acceptance
Parameters are chosen on `development` cases and **frozen** (`pf-...` fingerprint). `evaluate_acceptance` refuses to run without the frozen fingerprint, refuses parameters that differ from it, and refuses development cases; `evaluate_development` refuses acceptance cases. The code cannot stop someone from re-freezing after looking at acceptance results: **that discipline is procedural**, and tuning on the benchmark used to accept is a stop condition of the design (section 14 of the design document). **The 3 km candidate was not adopted** and the synthetic runs use `TEST_ONLY_PARAMETERS` (t_land 3000 m, t_coast 1000 m, t_border 3000 m, t_gap 500 m: test inputs, not recommendations).

## 5. SYNTHETIC results (MEASURED in the sandbox; prove machinery only)
Run: `python -m scripts.geo_benchmark --realm synthetic --split development --test-parameters` (and `--split acceptance --frozen-fingerprint pf-f315e39ab7b7988c`). Layers: L1 to L4 of `geo/synthetic.py`. Fingerprint of the test parameters: `pf-f315e39ab7b7988c`.

**Development**
| Category | n | consistent | abstain | false (any kind) | false province |
|---|---|---|---|---|---|
| inland | 2 | 2 | 0 | 0 | 0 |
| coastal | 2 | 2 | 0 | 0 | 0 |
| small_island | 2 | 2 | 0 | 0 | 0 |
| country_border | 3 | 1 | 2 | 0 | 0 |
| provincial_border | 1 | 1 | 0 | 0 | 0 |
| sea | 2 | 1 | 1 | 0 | 0 |
| outside_all_provinces | 2 | 2 | 0 | 0 | 0 |
| invalid_coordinates | 2 | 2 | 0 | 0 | 0 |
| **total** | 16 | 13 | 3 | 0 | 0 |

Abstentions: 
| Case | Class | Reason |
|---|---|---|
| syn-d-border-near | COASTAL_AMBIGUOUS | border |
| syn-d-province-over-foreign | COASTAL_AMBIGUOUS | border_disagreement |
| syn-d-shoreline | COASTAL_AMBIGUOUS | shoreline |

**Acceptance** (parameters frozen from the development run)
| Category | n | consistent | abstain | false (any kind) | false province |
|---|---|---|---|---|---|
| inland | 1 | 1 | 0 | 0 | 0 |
| coastal | 1 | 1 | 0 | 0 | 0 |
| small_island | 1 | 1 | 0 | 0 | 0 |
| country_border | 1 | 1 | 0 | 0 | 0 |
| provincial_border | 1 | 1 | 0 | 0 | 0 |
| sea | 1 | 1 | 0 | 0 | 0 |
| outside_all_provinces | 1 | 1 | 0 | 0 | 0 |
| invalid_coordinates | 1 | 1 | 0 | 0 | 0 |
| **total** | 8 | 8 | 0 | 0 | 0 |

Caveat: the fixture, the cases and the engine were written by the same author in the same round, so these cases are **not independent evidence** even inside the synthetic realm: a pass shows the machinery is wired as specified. With **no tolerance set** (`Parameters()`) the same development cases give 12 consistent, 4 abstain and still 0 false assignments: the engine abstains rather than guesses.

## 6. REAL_WORLD case table (never run here; every row `ground_truth = UNKNOWN`)
| Id | Name | Category | lat, lon | Coordinate status | Author's expectation (kind / province code or country) | What P3.1 recorded |
|---|---|---|---|---|---|---|
| real-palangka-raya | Palangka Raya | inland | -2.21, 113.92 | REPOSITORY_CONTROL_POINT | IDN_LAND / 62 | control point: correct in strict mode |
| real-wamena | Wamena | inland | -4.1, 138.95 | REPOSITORY_CONTROL_POINT | IDN_LAND / 95 | control point: correct in strict mode |
| real-pekanbaru | Pekanbaru | inland | 0.51, 101.45 | REPOSITORY_CONTROL_POINT | IDN_LAND / 14 | control point: correct in strict mode |
| real-jayapura | Jayapura | coastal | -2.53, 140.72 | REPOSITORY_CONTROL_POINT | IDN_LAND / 91 | unmatched in strict mode, 2.4 km from the Papua polygon |
| real-ambon | Ambon | coastal | -3.7, 128.18 | REPOSITORY_CONTROL_POINT | IDN_LAND / 81 | unmatched in strict mode, 0.1 km from the Maluku polygon |
| real-bengkulu | Bengkulu | coastal | -3.8, 102.26 | REPOSITORY_CONTROL_POINT | IDN_LAND / 17 | unmatched in strict mode, 0.4 km from the Bengkulu polygon |
| real-sumbawa-besar | Sumbawa Besar | coastal | -8.49, 117.42 | ESTIMATED | IDN_LAND / 52 | Sumbawa towns attributed correctly; 123 coastal observations were on land outside the polygon |
| real-dobo | Dobo (Aru Islands) | small_island | -5.77, 134.22 | P31_DOCUMENTED | IDN_LAND / 81 | 4.9 km from the polygon |
| real-waisai | Waisai (Raja Ampat) | small_island | -0.43, 130.83 | ESTIMATED | IDN_LAND / 96 | 3.5 km from the polygon |
| real-wangi-wangi | Wangi-Wangi (Wakatobi) | small_island | -5.32, 123.54 | ESTIMATED | IDN_LAND / 74 | 3.9 km; P3.1: outside Natural Earth land, cause not adjudicable |
| real-tual | Tual (Kei) | small_island | -5.64, 132.75 | ESTIMATED | IDN_LAND / 81 | 2.1 km from the polygon |
| real-namlea | Namlea (Buru) | small_island | -3.26, 127.09 | ESTIMATED | IDN_LAND / 81 | 1.7 km from the polygon |
| real-benteng-selayar | Benteng (Selayar) | small_island | -6.11, 120.46 | ESTIMATED | IDN_LAND / 73 | about 0 km (on the boundary); outside Natural Earth land |
| real-atambua | Atambua (Indonesian side, Timor) | country_border | -9.1, 124.89 | ESTIMATED | IDN_LAND / 53 | Timor towns fine |
| real-batugade-tls | Batugade (Timor-Leste side) | country_border | -8.93, 125.09 | ESTIMATED | FOREIGN_LAND / TLS | 14 Timor-Leste-land observations within 3 km of an Indonesian polygon |
| real-dili-tls | Dili (Timor-Leste) | country_border | -8.56, 125.57 | ESTIMATED | FOREIGN_LAND / TLS | foreign land, correctly unattributed |
| real-vanimo-png | Vanimo area (Papua New Guinea, lon 141.3) | country_border | -2.69, 141.3 | ESTIMATED | FOREIGN_LAND / PNG | 20 PNG-land observations within 3 km of an Indonesian polygon |
| real-banda-sea | Banda Sea | sea | -6.0, 128.0 | REPOSITORY_CONTROL_POINT | WATER | control point (open sea) |
| real-indian-ocean | Indian Ocean | sea | -12.0, 105.0 | REPOSITORY_CONTROL_POINT | WATER | control point (open sea) |
| real-pacific | Pacific | sea | 3.0, 135.0 | REPOSITORY_CONTROL_POINT | WATER | control point (open sea) |
| real-arafura-cluster | Arafura Sea, NOAA-20 25 Oct cluster | outside_all_provinces | -9.5, 134.3 | P31_DOCUMENTED | WATER | outside every polygon; 91.7% of the cluster rows on no Natural Earth land |
| real-invalid-zero | (0, 0) | invalid_coordinates | 0.0, 0.0 | INVALID_BY_DESIGN | INVALID | design edge case |
| real-invalid-nan | NaN longitude | invalid_coordinates | 0.5, nan | INVALID_BY_DESIGN | INVALID | design edge case |

Category with **no real-world case:** `provincial_border` (no documented real coordinate of a shared province boundary; requires an independent reference). Province codes are the SECONDARY ones of `docs/PROVINCE_CODE_MAPPING.md`.
**There is no real-world acceptance set**: it would need an independent reference or a documented survey (UNKNOWN). Every real-world case was already seen in P3.1, so all are `development`.

## 7. Limitations
* The real-world expectations are the author's, coordinates are partly estimated, nothing has been run against a real layer: **no accuracy statement of any kind can be made from this benchmark yet**.
* The sample is small and chosen, one place per case; it is not a random or area-weighted sample of Indonesia.
* A foreign-land or water case depends on the land layer used; Natural Earth omits small islands, so an `ESTIMATED` island coordinate may legitimately fall on "no land".
* Synthetic results say nothing about coastlines, datums, real island sizes or real borders.

## 8. UNKNOWN / not done
Independent ground truth for any real case; a real-world acceptance set; provincial-border real coordinates; results on BIG data (not obtained; terms UNKNOWN); results on Natural Earth (not downloaded in P3.2a); tolerance values.

## 9. Tests
`tests/test_geo_benchmark.py`: category coverage in both splits, disjoint splits, zero false assignments and exactly three abstentions on the synthetic development run, protocol errors, the metric catching deliberately wrong layers (false Indonesian, false foreign, false water, false province), abstention not counted as right or wrong, the real-world table's labels / coverage / unchanged coordinates (hash pin), CLI exit codes.
