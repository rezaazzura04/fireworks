# Real-world geographic benchmark: design, sets and protocol (P3.2a.1)

Written 2026-11-02. Evaluation phase: nothing in the application, the database, the migrations, the ingest, the API or the KPIs changed, and **no tolerance was adopted**. Results are in `docs/GEOGRAPHIC_BENCHMARK_RESULTS.md`, sources in `docs/GEOGRAPHIC_DATA_PROVENANCE.md`, limits and open decisions in `docs/GEOGRAPHIC_BENCHMARK_LIMITATIONS.md`.

## 1. What this benchmark is, and is not
It runs the unchanged P3.2a engine (`geo/territory.py`) on **real reference layers** and on points whose truth comes from sources the engine does not decide. **It is not an accuracy measurement against a field survey: no such ground truth exists in this work.** Every truth below is labelled with how independent it is. The engine's own output is never used as truth (`geo/evaluation.py` reads the truth from the case and the prediction from the engine only).

## 2. Truth kinds and independence (stated per case in the table)
| `independence` | Truth comes from | Independent of the layer under test? | Used for |
|---|---|---|---|
| `SECONDARY_ATTRIBUTE` | Natural Earth populated places v5.1.2: the place's **country and province attributes**, not any polygon | Partly: same producer (Natural Earth) as the land layer; the attribute is not a polygon test | scored headline (confidence MEDIUM) |
| `MARGIN_BASED` | open sea at least 50 km from every NE 10m land polygon | Margin far larger than any resolution error | scored headline (confidence HIGH, but easy) |
| `BY_DEFINITION` | invalid coordinates ((0,0), NaN, out of range) | n/a | scored, reported apart |
| `SELF_REFERENCE` | midpoint of the longest shared boundary of two provinces **in the legacy file** | **No**: derived from the layer under test | self-consistency only, reported apart |
| `UNSCORED_STRESS` | none (truth UNKNOWN) | n/a | sensitivity only: class distribution and cross-configuration change, never an error rate |
| `AUTHOR_EXPECTATION_GROUND_TRUTH_UNKNOWN` | the 23 cases documented in P3.1 / P3.2a (Jayapura, Ambon, Bengkulu, Dobo, Wangi-Wangi, Waisai, Sumbawa Besar, Arafura cluster, PNG / Timor-Leste side points, ...) | **No**: what a person who knows the place expects; some coordinates are `ESTIMATED` | reported apart, development only |

**Province truth is a set of codes.** Provinces split after the data vintage, so a Natural Earth `ADM1NAME` of `Papua` stands for {91, 93, 94, 95}, `Irian Jaya Barat` for {92, 96} and `Kalimantan Timur` for {64, 65}; any other name resolves to one code through `province_codes` (SECONDARY). A province code assigned outside the set is a *false province*; a case with an empty set is not scored for province.

## 3. Categories and counts (the frozen table: 742 cases)
| Category | development | acceptance | truth / independence |
|---|---|---|---|
| border_foreign | 1 | 0 | SECONDARY_ATTRIBUTE |
| coastal | 31 | 15 | SECONDARY_ATTRIBUTE |
| inland | 34 | 13 | SECONDARY_ATTRIBUTE |
| invalid_coordinates | 2 | 2 | BY_DEFINITION |
| neighbour_land | 27 | 7 | SECONDARY_ATTRIBUTE |
| provincial_border | 19 | 19 | SELF_REFERENCE |
| sea | 40 | 40 | MARGIN_BASED |
| small_island | 9 | 3 | SECONDARY_ATTRIBUTE |
| stress (8 bands) | 240 | 240 | UNSCORED_STRESS |

All nine required categories are present as cases, with these honest gaps: **`border_foreign` has one development case and none in acceptance** (Natural Earth lists almost no town within 25 km of a land border), and **`small_island` has 3 acceptance cases**. The land-border question is therefore tested mostly through the **unscored stress bands** (30 development + 30 acceptance points per band: Indonesian side and foreign side, 0-3 km from the Indonesia-PNG, Indonesia-Timor-Leste and Indonesia-Malaysia borders; 0-3 km onshore and 0-2 km offshore of the coast). "Outside every province polygon" is not a sampled category: it is a property of a point relative to the layer under test and is reported as a class (`IDN_LAND_NEAR_PROVINCE`, `IDN_LAND_UNASSIGNED`, `FOREIGN_LAND`, `WATER_UNSPECIFIED`, `COASTAL_AMBIGUOUS`).

## 4. Case record
`id` (stable: `ne512-<NE_ID>` for places, `p32a1-<stratum>-<seq>` for sampled points, `doc-<P3.2a case id>` for the documented cases), `name`, `lat`, `lon`, `category`, `truth_kind`, `truth_country`, `expected_provinces`, `independence`, `truth_source`, `confidence`, `coordinate_source`, `split`, `note`. The reference dataset version is in `truth_source` / `coordinate_source` (Natural Earth v5.1.1 / v5.1.2). Coordinates that are estimates carry `ESTIMATED` (documented cases) with the reason. The table (`backend/geo/real_world_sets.py`) holds points and labels only, **no geometry**, and is produced by `scripts/geo_make_real_cases.py` from local reference files (deterministic: byte-identical on a second generation, tested on a synthetic mini set; the real generation was repeated and compared).

## 5. Development and acceptance (mandatory separation)
* **Split:** places by a hash of their Natural Earth id (every fourth one is acceptance); sampled strata by two different seeds (development 20261102, acceptance 20261103); provincial-border points alternate. The documented cases are all development.
* **Freeze, before any engine run on these cases (sandbox clock 21:10 UTC, 2026-11-02):** case file SHA-256 `8dc41756dedde2c1881eb31605c44fcecace4394c094cb2bc99ffff8b30fbef3`; development set (403 cases) `c6a28dc92b130878369694f43e8c2f932d715a3bc347727f3dbd872139530a15`; acceptance set (339 cases) `7adabf19ee0a8fb621dad4f468847ff3ba49daec6c9df7faaa4004ce1716d323`. The hashes are pinned in `tests/test_geo_real_world_sets.py`.
* **Experiment grid, fixed in code before the acceptance run** (SHA-256 `4cd0362d3d5f767546fb4d5a82e249e6fa8c1770e1fc3e92e5ec695e71049e68`): C0 nothing set; C1 t_land 1000 / t_gap 500 / t_coast 500 / t_border 1000 m; C2 the P3.1 candidate 3000 / 500 / 1000 / 3000; C3 5000 / 500 / 2000 / 5000; C4 10000 / 500 / 5000 / 10000. **These are experiments, not adopted values; no configuration was selected; every one is reported.**
* **The runner enforces the protocol:** `scripts/geo_realworld_eval.py --split acceptance` refuses (exit 2) unless it is given the frozen grid hash and the frozen acceptance-case hash and both equal the current ones (tested, including the refusal paths). Acceptance was run **once**, after development.
* **Limit of the protocol:** the code cannot stop someone from re-freezing after looking; that discipline is procedural. No case was moved, edited or added after any result was seen.
* **Acceptance is NOT independent enough to declare a pass.** It is a held-out part of the same sources as development (same producer, same coordinate error mode), most of its scored cases are easy (40 of 99 are open sea), 19 are self-referential, and it has no land-border place and 3 small islands. **No pass is claimed.** What acceptance does show is whether the development behaviour repeats on unseen points (section 4 of the results document).

## 6. Changelog of the benchmark
| When (sandbox clock) | Change |
|---|---|
| 2026-11-02 21:08 | first generation of the case table (742 cases); a serialisation bug (`nan` replaced inside a place name) was found while importing the table and fixed in the generator before any engine run |
| 2026-11-02 21:10 | regenerated; determinism confirmed (identical bytes); **frozen** (hashes above) |
| 2026-11-02 21:12 | development run (426 cases: 403 + the 23 documented cases) |
| 2026-11-03 02:19 | acceptance run, once, with the frozen hashes (339 cases) |
| after the runs | **no change** to any case, coordinate, expectation or grid |
Known issues found **after** the runs are recorded in the limitations document and **not** corrected in the table (for example the Bekasi attribute conflict).

## 7. Running it (offline; sandbox or local)
```
cd backend
python -m scripts.geo_make_real_cases --data-dir REFDIR --out geo/real_world_sets.py     # only to regenerate; the shipped table is already frozen
python -m scripts.geo_realworld_eval --data-dir REFDIR --split development --out dev.json
python -m scripts.geo_realworld_eval --data-dir REFDIR --split acceptance --frozen-grid-sha256 4cd0362d3d5f767546fb4d5a82e249e6fa8c1770e1fc3e92e5ec695e71049e68 \
        --frozen-acceptance-sha256 7adabf19ee0a8fb621dad4f468847ff3ba49daec6c9df7faaa4004ce1716d323 --out acc.json
```
`REFDIR` holds the reference files listed in `docs/GEOGRAPHIC_DATA_PROVENANCE.md` (**not shipped**; a missing file is reported `NOT AVAILABLE` and no substitute is looked for). The runner is read-only on its inputs (tested), deterministic (tested), and writes only the report. The reports of the runs described here are in `docs/results/` (metrics only, no geometry).
