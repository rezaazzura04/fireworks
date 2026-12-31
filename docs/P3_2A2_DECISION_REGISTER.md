# P3.2a.2 decision register (geographic decisions: all OPEN)

Written 2026-11-06. Baseline: FireWorks-p3-2a1-20261103.zip (SHA-256 `32c798ad0aa1fadf3cd1816015e49b50fb9fb8bbb5aee6bcc55e8d910206ff90`). Evidence is quoted from the **frozen** P3.2a.1 documents and reports (`docs/GEOGRAPHIC_BENCHMARK_RESULTS.md`, `..._LIMITATIONS.md`, `GEOGRAPHIC_DATA_PROVENANCE.md`, `docs/results/*.json`); nothing was re-run and no conclusion of those documents was changed.

## Rules of this register
1. **Only the project owner changes a status.** Every decision is `OPEN` until the owner writes `APPROVED`, `REJECTED` or `DEFERRED` in the *Owner approval* line with a date. This register, a test, a default value or a document never decides anything.
2. A recommendation below is a **technical recommendation**, not a decision and not a default. Nothing in the code implements any of them (the engine keeps every tolerance unset, assigns no province by proximity, never infers maritime jurisdiction).
3. The numbers describe the **test data set** (142 development / 78 acceptance headline cases and the stress bands). They are sensitivities of that set, **not real-world error rates**, and there is no independent ground truth behind them.

## Summary
| # | Decision | Status | Owner approval |
|---|---|---|---|
| D1 | Production tolerances (`t_coast_m`, `t_land_m`, `t_gap_m`, `t_border_m`) | OPEN | not given |
| D2 | Province assignment by proximity | OPEN | not given |
| D3 | Natural Earth as the initial land / country mask | OPEN | not given |
| D4 | Legacy 38-province layer as a primary source | OPEN | not given |
| D5 | Maritime classification (L3) | OPEN | not given |
| D6 | Water mask (L4) | OPEN | not given |
| D7 | Database migration for territorial classification | OPEN | not given |
| D8 | Treatment of the 38 provincial-edge points derived from the legacy file | OPEN | not given |
| D9 | Byte verification of the Natural Earth data against the official CDN package | OPEN | not given |

---

## D1. Production tolerances
* **Parameters:** `t_coast_m`, `t_land_m`, `t_gap_m`, `t_border_m` (all unset in the engine; unset means abstain, not zero).
* **Evidence available (frozen P3.2a.1):** on the headline group, layer sets A (legacy + NE10) and B (NE admin-1 + NE10) are identical for C1-C4 (100% coverage, 0 false); they differ on documented small-island / coastal cases (A: 21 consistent + 2 abstain at C1-C3, 20 + 3 at C4) and on stress bands. With the 50m land layer (set C) a small coast tolerance leaves small-island cases claimed as water (1 false water in the headline group at C1 and C2; 4 / 2 / 2 / 0 among documented cases for C1-C4) and a large one removes it at the price of coverage (97.2% headline, 69.6% documented at C4). `t_border_m` >= 3 km turns all 90 development foreign-side band points into `COASTAL_AMBIGUOUS`; unset, 40 of 90 are `FOREIGN_LAND` and 50 ambiguous (legacy polygons cover foreign land). C0 to C2 changes 29.8% of development classes with 0 Indonesian-claim flips. A 1 km coordinate shift changes 13.6% (development).
* **Evidence missing:** independent coastal, small-island, land-border and provincial-border points (>= 50 each); a finer coastline; a second independent land / country source; the error behaviour of each parameter on independent truth.
* **Alternatives:** (a) adopt nothing until independent evidence exists; (b) adopt a conservative border value only; (c) adopt a full set now; (d) per-resolution values.
* **Risks:** (b) fixes one parameter from data whose truth is UNKNOWN there; (c) fixes values from a set where 4 of 5 configurations look identical, so the choice would be arbitrary; any value couples to the land layer chosen in D3 (50m and 10m behave differently); a larger tolerance buys coverage with abstention or ambiguity, a smaller one with false water.
* **Technical recommendation (not a decision):** (a). Decide each parameter separately and per land-layer resolution after an independent acceptance set exists. Do not select a value because one configuration shows 100% consistency.
* **Owner approval:** _none_ · **Status: OPEN**

## D2. Province assignment by proximity
* **Evidence available:** with the legacy layer, 14 of 14 `IDN_LAND_NEAR_PROVINCE` cases that had a province expectation (8 + 4 development, 2 acceptance) had the right province as nearest (0 wrong); distances of Indonesian-land places outside a polygon were 4 m to 2.6 km, one at 11.5 km stayed unassigned; Natural Earth admin-1 has no such cases (no gaps by construction). The engine reports `nearest_province_code` as evidence and never assigns.
* **Evidence missing:** failure rate near province borders and on islands between provinces; behaviour on independent truth; the margin that would make assignment safe.
* **Alternatives:** (a) never assign by proximity; (b) assign only with a margin over the second-nearest province and a labelled method; (c) assign freely within a tolerance.
* **Risks:** (b) and (c) store a province for observations outside any polygon; 14 cases from one producer cannot show the failure rate; (c) risks wrong KPIs by province.
* **Recommendation:** (a) for now. If (b) is later approved, require the margin, a separate method label, and an independent test.
* **Owner approval:** _none_ · **Status: OPEN**

## D3. Natural Earth as the initial land / country mask
* **Evidence available:** public domain (OFFICIAL, terms read 2026-11-02); no overlap or gap at the PNG / Timor-Leste / Malaysia land borders; Indonesia polygon identical in v5.0.0 and v5.1.1; but it is a 1:10,000,000 product (264 Indonesian parts, 12 under 10 km2); 10m and 50m disagree on 40,977 / 24,991 km2; the 50m border puts 11-12 of 90 foreign-side points on the Indonesian side; 10m puts 0.
* **Evidence missing:** comparison with a finer coastline; independent land / country truth; byte verification against the official CDN (D9).
* **Alternatives:** (a) accept as a coarse mask only; (b) require a finer coastline first; (c) reject.
* **Risks:** (a) coast-level and small-island attribution would inherit its generalisation; (c) leaves no legal land mask.
* **Recommendation:** (a) restricted to "coarse mask, ambiguity near the coast", conditional on D9 and on a finer coastline being compared; never as an administrative boundary.
* **Owner approval:** _none_ · **Status: OPEN**

## D4. Legacy 38-province layer as a primary source
* **Evidence available:** 38 features (current structure); 2 invalid geometries (repair changes area by 0.005%); `KODE_PROV` wrong for 4 provinces (codes come from the name mapping instead); 2.77% of Natural Earth 10m Indonesian land is not covered and 2.06% of its area lies outside that land; it covers foreign land at 50 of 90 border-band points. The user's local copy is NOT AVAILABLE; the upstream copy's hash equals the pin; **provenance and licence UNKNOWN**.
* **Evidence missing:** producer and licence; BIG's written terms and layer (see the acquisition plan, item 1).
* **Alternatives:** (a) development / analysis only; (b) use as primary; (c) replace by a BIG layer.
* **Risks:** (b) imports gaps, generalisation and an unverified licence into production; (c) depends on BIG's terms.
* **Recommendation:** (a), and pursue (c). Never substitute Natural Earth admin-1 (33 provinces) silently for the 38.
* **Owner approval:** _none_ · **Status: OPEN**

## D5. Maritime classification (L3)
* **Evidence available:** none on real data. `WATER_UNSPECIFIED` makes no jurisdiction claim; 40 margin-based sea points were consistent. There is no L3 constructor from province polygons.
* **Evidence missing:** any authoritative zone layer (territorial sea, EEZ, provincial sea limits) and its terms.
* **Alternatives:** (a) keep `WATER_UNSPECIFIED` without a zone; (b) add zone labels from an authoritative layer later.
* **Risks:** a province-derived zone would be an invention; provincial sea limits are legally defined and not inferable.
* **Recommendation:** (a) until a legal layer exists.
* **Owner approval:** _none_ · **Status: OPEN**

## D6. Water mask (L4)
* **Evidence available:** the L4 rule exists and is tested on synthetic data (land and water disagreement makes the point `COASTAL_AMBIGUOUS`); no real mask was evaluated.
* **Evidence missing:** a candidate mask, its terms, and its agreement with the land layer.
* **Alternatives:** (a) none for now; (b) adopt a mask after evaluation.
* **Risks:** a mask finer than the land layer will disagree with it near every coast: that is the point, but the abstention it causes is unmeasured.
* **Recommendation:** (a); evaluate together with the fine coastline (acquisition plan, item 3).
* **Owner approval:** _none_ · **Status: OPEN**

## D7. Database migration for territorial classification
* **Evidence available:** the engine is pure and tested; the P3.2a.1 design (`docs/TERRITORIAL_CLASSIFICATION_DESIGN.md`) sketches additive storage; nothing is migrated.
* **Evidence missing:** an independent acceptance set; a land-layer decision (D3); tolerance decisions (D1); province-by-proximity decision (D2); the primary boundary source (D4); the exit criteria below, approved.
* **Alternatives:** (a) no migration; (b) additive migration storing class, reasons and layer versions only, without province-by-tolerance, after the prerequisites; (c) migrate now.
* **Risks:** (c) would store classifications whose reliability near coasts and borders is unmeasured, and backfilling them would touch every stored observation.
* **Recommendation:** (a) now; (b) only after the prerequisites and an approved migration plan.
* **Owner approval:** _none_ · **Status: OPEN**

## D8. The 38 provincial-edge points derived from the legacy file
* **Evidence available:** `backend/geo/real_world_sets.py` contains 38 `SELF_REFERENCE` points (midpoints of shared boundaries computed from the legacy file); they are reported apart and are not independent; removing them changes no headline number. The file's licence is UNKNOWN; the points are 38 coordinates, not the dataset.
* **Evidence missing:** a legal opinion on derived coordinates (not requested here).
* **Alternatives:** (a) keep (reproducible self-consistency check); (b) remove from future releases; (c) replace by independent provincial-border points.
* **Risks:** (a) carries derived data from an unclear-licence file; (b) removes a self-consistency test; changing the frozen table needs a new freeze and a changelog entry.
* **Recommendation:** (c) is the real fix; until then (a) with the disclosure already in the P3.2a.1 limitations. The frozen table was **not** modified in this phase.
* **Owner approval:** _none_ · **Status: OPEN**

## D9. Byte verification of Natural Earth against the official CDN package
* **Evidence available:** the data came from the official GitHub repository at tags v5.1.1 / v5.1.2 / v5.0.0 (GeoJSON conversions); the official CDN (`naciscdn.org`) did not resolve from the sandbox; SHA-256 of every file used is recorded in `GEOGRAPHIC_DATA_PROVENANCE.md`.
* **Evidence missing:** the CDN zips and a comparison of their geometry with the GeoJSON used.
* **Alternatives:** (a) accept the GitHub copy as the official project copy; (b) verify against the CDN zips from a machine that can reach them (procedure in the acquisition plan, item 6); (c) re-run P3.2a.1 on the CDN data.
* **Risks:** until (b), "official source" is a statement about the repository, not about the CDN bytes; a stronger sourcing claim must wait for it.
* **Recommendation:** (b), cheap and read-only; do not make a stronger provenance claim before it.
* **Owner approval:** _none_ · **Status: OPEN**

---

## Exit criteria for considering P3.2b (PROPOSED, not approved)
All of: an independent acceptance set (the plan's schema, >= 50 independent points per hard category, validator PASS, leakage gates PASS, frozen before use); the hard categories represented in both splits; the layer sources and their licences decided (D3, D4, D9); tolerances decided explicitly (D1); false-assignment and abstention risk accepted in writing, with the per-class numbers; D2 decided; this register's D5-D7 decided; the exit criteria themselves approved by the owner.
**Owner approval of the exit criteria:** _none_ · **Status: OPEN**
