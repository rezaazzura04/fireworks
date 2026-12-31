# Real-world geographic benchmark: results (P3.2a.1)

Written 2026-11-02. **MEASURED** in the sandbox on the data of `docs/GEOGRAPHIC_DATA_PROVENANCE.md` with the **unchanged** P3.2a engine. **Read section 9 first: these results do not show real-world accuracy, they are not a pass, and no tolerance is adopted.** Raw reports: `docs/results/geo_eval_p32a1_development_results.json` (SHA-256 `c7b366ef197ea22dacfd6654774e7feb0a679adcded281b8aff3f868dc3d6fd8`) and `..._acceptance_results.json` (`1c30b0e05735ea77c4e28c14cf8ee6a55ed6809008b1972afac02d2e5821a868`); freeze record `..._freeze.json`.

## 1. Setup in one paragraph
Three layer sets: **A** = legacy 38-province file (2 invalid geometries repaired with `make_valid`) + Natural Earth 10m countries; **B** = Natural Earth admin-1 (33 provinces) + Natural Earth 10m countries; **C** = legacy file + Natural Earth 50m countries. The land layer was clipped to lon 90-146, lat -15..12 (geometry inside unchanged). Five tolerance configurations C0-C4 (`docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md` section 5), all reported, none chosen. Case counts: development 426 (403 + 23 documented), acceptance 339.
**Headline scoring group** ("scored, independent-ish truth") = `SECONDARY_ATTRIBUTE` places + `MARGIN_BASED` open sea: development 142 cases (102 + 40), acceptance 78 (38 + 40). Everything else is reported **apart** (section 5). Rules for unknown / ambiguous / abstain / false: `geo/evaluation.py` docstring (abstention is neither right nor wrong; it is counted and reported).

## 2. Development: headline group, every layer set and configuration
| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 142 | 102 | 40 | 0 | 0 | 0 | 0 / 65 | 71.8% |
| A_legacy38+NE10 / C1_1km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 65 | 100.0% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 65 | 100.0% |
| A_legacy38+NE10 / C3_5km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 65 | 100.0% |
| A_legacy38+NE10 / C4_10km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 65 | 100.0% |
| B_NEadmin1+NE10 / C0_unset | 142 | 102 | 40 | 0 | 0 | 0 | 0 / 74 | 71.8% |
| B_NEadmin1+NE10 / C1_1km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 74 | 100.0% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 74 | 100.0% |
| B_NEadmin1+NE10 / C3_5km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 74 | 100.0% |
| B_NEadmin1+NE10 / C4_10km | 142 | 142 | 0 | 0 | 0 | 0 | 0 / 74 | 100.0% |
| C_legacy38+NE50 / C0_unset | 142 | 99 | 43 | 0 | 0 | 0 | 0 / 65 | 69.7% |
| C_legacy38+NE50 / C1_1km | 142 | 139 | 2 | 0 | 0 | 1 | 0 / 65 | 98.6% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 142 | 139 | 2 | 0 | 0 | 1 | 0 / 65 | 98.6% |
| C_legacy38+NE50 / C3_5km | 142 | 139 | 3 | 0 | 0 | 0 | 0 / 65 | 97.9% |
| C_legacy38+NE50 / C4_10km | 142 | 138 | 4 | 0 | 0 | 0 | 0 / 65 | 97.2% |

False Indonesian = claims Indonesian land where the truth is foreign land or water; false foreign / false water likewise; false province = a province code assigned outside the expected set (a set, see the benchmark document). `n / m` = false provinces / cases where a province was scored.

## 3. Acceptance (run once, after the freeze): headline group
| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 78 | 38 | 40 | 0 | 0 | 0 | 1 / 29 | 48.7% |
| A_legacy38+NE10 / C1_1km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| A_legacy38+NE10 / C3_5km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| A_legacy38+NE10 / C4_10km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| B_NEadmin1+NE10 / C0_unset | 78 | 38 | 40 | 0 | 0 | 0 | 0 / 31 | 48.7% |
| B_NEadmin1+NE10 / C1_1km | 78 | 78 | 0 | 0 | 0 | 0 | 0 / 31 | 100.0% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 78 | 78 | 0 | 0 | 0 | 0 | 0 / 31 | 100.0% |
| B_NEadmin1+NE10 / C3_5km | 78 | 78 | 0 | 0 | 0 | 0 | 0 / 31 | 100.0% |
| B_NEadmin1+NE10 / C4_10km | 78 | 78 | 0 | 0 | 0 | 0 | 0 / 31 | 100.0% |
| C_legacy38+NE50 / C0_unset | 78 | 38 | 40 | 0 | 0 | 0 | 1 / 29 | 48.7% |
| C_legacy38+NE50 / C1_1km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| C_legacy38+NE50 / C3_5km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |
| C_legacy38+NE50 / C4_10km | 78 | 78 | 0 | 0 | 0 | 0 | 1 / 29 | 100.0% |

## 4. Comparison of development and acceptance
* The pattern repeats: **0 false Indonesian, 0 false foreign, 0 false water** for layer sets A and B at every configuration in both splits; set C (50m) has 1 false water in development (Sandakan, Malaysia, falls off the generalised 50m coast at C1 and C2) and none in acceptance.
* Coverage differs only because of the open-sea share: with **no tolerance set (C0) the engine abstains on all 40 sea points** (it will not call anything water without a coast tolerance), which is 28% of the development headline group and 51% of the acceptance one. With any tolerance of C1-C4 coverage is 100% on A and B.
* **This repeat is weak evidence**: acceptance shares the producer and the error mode of development and most of its cases are easy (section 9).
* False province, acceptance, set A: **1 of 29** = **Bekasi**: the Natural Earth place attribute says `Jakarta Raya` (31) and the legacy polygon returns 32 (West Java). The author's assessment is that this is a **truth error** (Bekasi is in West Java; NOT VERIFIED against an official source). The case was **not** removed or changed (frozen). Set B shows 0 of 31 because it returns 31 there. See the limitations document.

## 5. Per-group and per-category results (layer set A, config C2 = the P3.1 candidate, an experiment)
### 5.1 Development, per category (scored cases of the headline group and the by-definition group)
| Category | scored | consistent | abstain | false Indonesian | false foreign | false water | false province |
|---|---|---|---|---|---|---|---|
| inland | 34 | 34 | 0 | 0 | 0 | 0 | 0 |
| coastal | 31 | 31 | 0 | 0 | 0 | 0 | 0 |
| small_island | 9 | 9 | 0 | 0 | 0 | 0 | 0 |
| provincial_border | 19 | 19 | 0 | 0 | 0 | 0 | 0 |
| neighbour_land | 27 | 27 | 0 | 0 | 0 | 0 | 0 |
| border_foreign | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| sea | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| invalid_coordinates | 2 | 2 | 0 | 0 | 0 | 0 | 0 |

### 5.2 Acceptance, per category
| Category | scored | consistent | abstain | false Indonesian | false foreign | false water | false province |
|---|---|---|---|---|---|---|---|
| inland | 13 | 13 | 0 | 0 | 0 | 0 | 1 |
| coastal | 15 | 15 | 0 | 0 | 0 | 0 | 0 |
| small_island | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| provincial_border | 19 | 19 | 0 | 0 | 0 | 0 | 0 |
| neighbour_land | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| sea | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| invalid_coordinates | 2 | 2 | 0 | 0 | 0 | 0 | 0 |

### 5.3 Confusion matrix, headline group, A / C2 (truth in rows, predicted class in columns)
Development:

| truth \ predicted | IN_PROV | NEAR | UNASSIGNED | FOREIGN | WATER | AMBIG | UNKNOWN |
|---|---|---|---|---|---|---|---|
| IDN_LAND | 65 | 8 | 1 | 0 | 0 | 0 | 0 |
| FOREIGN_LAND | 0 | 0 | 0 | 28 | 0 | 0 | 0 |
| WATER | 0 | 0 | 0 | 0 | 40 | 0 | 0 |

Acceptance:

| truth \ predicted | IN_PROV | NEAR | UNASSIGNED | FOREIGN | WATER | AMBIG | UNKNOWN |
|---|---|---|---|---|---|---|---|
| IDN_LAND | 29 | 2 | 0 | 0 | 0 | 0 | 0 |
| FOREIGN_LAND | 0 | 0 | 0 | 7 | 0 | 0 | 0 |
| WATER | 0 | 0 | 0 | 0 | 40 | 0 | 0 |

### 5.4 Precision and recall per kind (headline group, A / C2; recall counts an abstention as a miss)
Development:

| Kind | truth n | claims n | true claims | precision | recall (abstention = miss) | conditional recall |
|---|---|---|---|---|---|---|
| IDN_LAND | 74 | 74 | 74 | 1.000 | 1.000 | 1.000 |
| FOREIGN_LAND | 28 | 28 | 28 | 1.000 | 1.000 | 1.000 |
| WATER | 40 | 40 | 40 | 1.000 | 1.000 | 1.000 |

Acceptance:

| Kind | truth n | claims n | true claims | precision | recall (abstention = miss) | conditional recall |
|---|---|---|---|---|---|---|
| IDN_LAND | 31 | 31 | 31 | 1.000 | 1.000 | 1.000 |
| FOREIGN_LAND | 7 | 7 | 7 | 1.000 | 1.000 | 1.000 |
| WATER | 40 | 40 | 40 | 1.000 | 1.000 | 1.000 |

These ones are 1.000 because there is **no false claim and no abstention at C2 in this group**; with C0 recall of WATER drops to 0 (40 abstentions). They are not estimates of real-world precision (section 9).

### 5.5 Documented cases (author expectation, ground truth UNKNOWN; development only; **not** accuracy)
| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 23 | 17 | 6 | 0 | 0 | 0 | 0 / 6 | 73.9% |
| A_legacy38+NE10 / C1_1km | 23 | 21 | 2 | 0 | 0 | 0 | 0 / 6 | 91.3% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 23 | 21 | 2 | 0 | 0 | 0 | 0 / 6 | 91.3% |
| A_legacy38+NE10 / C3_5km | 23 | 21 | 2 | 0 | 0 | 0 | 0 / 6 | 91.3% |
| A_legacy38+NE10 / C4_10km | 23 | 20 | 3 | 0 | 0 | 0 | 0 / 6 | 87.0% |
| B_NEadmin1+NE10 / C0_unset | 23 | 17 | 6 | 0 | 0 | 0 | 0 / 12 | 73.9% |
| B_NEadmin1+NE10 / C1_1km | 23 | 21 | 1 | 0 | 0 | 1 | 0 / 12 | 95.7% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 23 | 21 | 2 | 0 | 0 | 0 | 0 / 12 | 91.3% |
| B_NEadmin1+NE10 / C3_5km | 23 | 21 | 2 | 0 | 0 | 0 | 0 / 12 | 91.3% |
| B_NEadmin1+NE10 / C4_10km | 23 | 20 | 3 | 0 | 0 | 0 | 0 / 12 | 87.0% |
| C_legacy38+NE50 / C0_unset | 23 | 13 | 10 | 0 | 0 | 0 | 0 / 6 | 56.5% |
| C_legacy38+NE50 / C1_1km | 23 | 17 | 2 | 0 | 0 | 4 | 0 / 6 | 91.3% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 23 | 17 | 4 | 0 | 0 | 2 | 0 / 6 | 82.6% |
| C_legacy38+NE50 / C3_5km | 23 | 17 | 4 | 0 | 0 | 2 | 0 / 6 | 82.6% |
| C_legacy38+NE50 / C4_10km | 23 | 16 | 7 | 0 | 0 | 0 | 0 / 6 | 69.6% |

By category (A / C2):

| Documented case category (author expectation) | n | consistent | abstain | false Indonesian | false foreign | false water | false province |
|---|---|---|---|---|---|---|---|
| documented_coastal | 4 | 3 | 1 | 0 | 0 | 0 | 0 |
| documented_country_border | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| documented_inland | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| documented_invalid_coordinates | 2 | 2 | 0 | 0 | 0 | 0 | 0 |
| documented_outside_all_provinces | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| documented_sea | 3 | 3 | 0 | 0 | 0 | 0 | 0 |
| documented_small_island | 6 | 5 | 1 | 0 | 0 | 0 | 0 |

At C2 / set A two cases abstain (`COASTAL_AMBIGUOUS`): **Bengkulu** and **Wangi-Wangi**. With the 50m land layer (set C) the small-island cases turn into **false water** relative to the author's expectation (C1: 4, C2: 2, C3: 2, C4: 0), at the price of coverage (91.3% -> 82.6% -> 82.6% -> 69.6%). **These cases already served in P3.1, which is why they are development; the numbers say how the engine treats those places, not how often it is right.**

### 5.6 Self-reference (provincial borders; derived from the legacy file; **not independent**)
Development, then acceptance:

| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| B_NEadmin1+NE10 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 1 / 19 | 100.0% |
| B_NEadmin1+NE10 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 1 / 19 | 100.0% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 1 / 19 | 100.0% |
| B_NEadmin1+NE10 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 1 / 19 | 100.0% |
| B_NEadmin1+NE10 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 1 / 19 | 100.0% |
| C_legacy38+NE50 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |

| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| A_legacy38+NE10 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| B_NEadmin1+NE10 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 3 / 19 | 100.0% |
| B_NEadmin1+NE10 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 3 / 19 | 100.0% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 3 / 19 | 100.0% |
| B_NEadmin1+NE10 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 3 / 19 | 100.0% |
| B_NEadmin1+NE10 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 3 / 19 | 100.0% |
| C_legacy38+NE50 / C0_unset | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C1_1km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C3_5km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |
| C_legacy38+NE50 / C4_10km | 19 | 19 | 0 | 0 | 0 | 0 | 0 / 19 | 100.0% |

For set A every shared-edge point returns one of its two provinces (19 / 19 and 19 / 19, `on_boundary` rule), which is a **self-consistency** check. Set B shows 1 and 3 "false provinces" **only because** the Natural Earth layer has no Papua Selatan / Tengah / Pegunungan / Barat Daya: the cross-source edition conflict, not an error.

### 5.7 Invalid coordinates (by definition)
| Run | scored | consistent | abstain | false Indonesian | false foreign | false water | false province / province-scored | coverage |
|---|---|---|---|---|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| A_legacy38+NE10 / C1_1km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| A_legacy38+NE10 / C2_p31_candidate_3km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| A_legacy38+NE10 / C3_5km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| A_legacy38+NE10 / C4_10km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| B_NEadmin1+NE10 / C0_unset | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| B_NEadmin1+NE10 / C1_1km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| B_NEadmin1+NE10 / C3_5km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| B_NEadmin1+NE10 / C4_10km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| C_legacy38+NE50 / C0_unset | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| C_legacy38+NE50 / C1_1km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| C_legacy38+NE50 / C2_p31_candidate_3km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| C_legacy38+NE50 / C3_5km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |
| C_legacy38+NE50 / C4_10km | 2 | 2 | 0 | 0 | 0 | 0 | 0 / 0 | 100.0% |

## 6. False assignments
* **Scored cases, headline group:** false Indonesian **0** (development: 0 of the 68 foreign-land and water cases; acceptance: 0 of 47), false foreign **0**, false water **0** (A and B); false province **0** (development) and **1** (acceptance, Bekasi, probable truth error). As an indicative upper bound only (rule of three, 95%, **assumes independent random cases, which these are not**): false Indonesian below about 4.4% (development) and 6.4% (acceptance) of foreign / water points.
* **Everything else** (author expectation, self-reference, stress bands) is **not** an error rate. In particular the **foreign-side stress bands** (90 + 90 points within 3 km of a land border, foreign side per Natural Earth 10m) show what the *engine could do wrong* near a border:
| Layer set / config | foreign-side band points | claimed Indonesian | ambiguous |
|---|---|---|---|
| A_legacy38+NE10 / C0_unset | 90 | 0 | 50 |
| A_legacy38+NE10 / C1_1km | 90 | 0 | 62 |
| A_legacy38+NE10 / C2_p31_candidate_3km | 90 | 0 | 90 |
| A_legacy38+NE10 / C3_5km | 90 | 0 | 90 |
| A_legacy38+NE10 / C4_10km | 90 | 0 | 90 |
| B_NEadmin1+NE10 / C0_unset | 90 | 0 | 0 |
| B_NEadmin1+NE10 / C1_1km | 90 | 0 | 39 |
| B_NEadmin1+NE10 / C2_p31_candidate_3km | 90 | 0 | 90 |
| B_NEadmin1+NE10 / C3_5km | 90 | 0 | 90 |
| B_NEadmin1+NE10 / C4_10km | 90 | 0 | 90 |
| C_legacy38+NE50 / C0_unset | 90 | 11 | 41 |
| C_legacy38+NE50 / C1_1km | 90 | 11 | 50 |
| C_legacy38+NE50 / C2_p31_candidate_3km | 90 | 11 | 64 |
| C_legacy38+NE50 / C3_5km | 90 | 11 | 76 |
| C_legacy38+NE50 / C4_10km | 90 | 11 | 79 |
| E_legacy38+NE10v5.0.0 / C2_p31_candidate_3km | 90 | 0 | 90 |
| F_legacy38+NE10_IDN_POV / C2_p31_candidate_3km | 90 | 0 | 90 |
| G_legacy38(buffer0)+NE10 / C2_p31_candidate_3km | 90 | 0 | 90 |
  (development; acceptance is similar: 0 claimed Indonesian for sets A and B at every configuration, **12 of 90 for set C**). **Natural Earth 10m as land layer: 0 points claimed Indonesian at any configuration; Natural Earth 50m as land layer: 11 of 90 (dev) and 12 of 90 (acc), at every configuration, because the 50m border lies elsewhere.** Which border is right is UNKNOWN here; the indicator shows that the *source of the land layer* decides whether a foreign-side point near the border can be called Indonesian. A larger `t_border_m` does not fix that for set C (it only adds ambiguity).
* The legacy province polygons cover Natural Earth foreign land at 50 of 90 development foreign-side band points (PNG 26, Timor-Leste 17, Malaysia 7): the engine returns `COASTAL_AMBIGUOUS(border_disagreement)`; it never returns an Indonesian class for them (MEASURED).

## 7. Coverage, abstention and the tolerance trade-off
* **Unset tolerances** (C0): development coverage 71.8%, acceptance 48.7% (sea abstains); 0 false assignment. The engine abstains rather than guesses, as designed.
* **C1 to C4 on layer sets A and B** change nothing in the headline group (100% coverage, 0 false); the differences are in the **documented small-island / coastal cases** (A: 21 consistent + 2 abstain at C1-C3, 20 + 3 at C4) and in the **stress bands**.
* **Layer set C (50m)**: the trade-off is explicit: a **small** coast tolerance leaves more small-island cases claimed as *water* (false water 1 in the headline group at C1 and C2; 4 / 2 / 2 / 0 among the documented cases for C1-C4); a **large** one removes the false water but **loses coverage** (headline 97.2% and documented cases 69.6% at C4). **Nothing here chooses a value.**
* `t_border_m` >= 3 km turns **all 90** foreign-side band points into `COASTAL_AMBIGUOUS` (set A, C2-C4); with it unset 40 of 90 are `FOREIGN_LAND` and 50 ambiguous (the layer conflict above). Coverage on foreign points near a border is the price of never calling a border point Indonesian.
* Stress bands, set A, development (counts of 30 points per band; truth UNKNOWN, unscored):

| Stress band (truth UNKNOWN, unscored) | config | IN_PROVINCE | IDN_LAND_NEAR_PROVINCE | IDN_LAND_UNASSIGNED | FOREIGN_LAND | WATER_UNSPECIFIED | AMBIG | UNKNOWN |
|---|---|---|---|---|---|---|---|---|
| foreign_side_0_3km_MYS | C0 | 0 | 0 | 0 | 23 | 0 | 7 | 0 |
| foreign_side_0_3km_PNG | C0 | 0 | 0 | 0 | 4 | 0 | 26 | 0 |
| foreign_side_0_3km_TLS | C0 | 0 | 0 | 0 | 13 | 0 | 17 | 0 |
| idn_side_0_3km_MYS | C0 | 19 | 0 | 11 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_PNG | C0 | 29 | 0 | 1 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_TLS | C0 | 26 | 0 | 4 | 0 | 0 | 0 | 0 |
| offshore_0_2km | C0 | 6 | 0 | 0 | 0 | 0 | 24 | 0 |
| onshore_0_3km | C0 | 23 | 0 | 7 | 0 | 0 | 0 | 0 |
| foreign_side_0_3km_MYS | C2 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| foreign_side_0_3km_PNG | C2 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| foreign_side_0_3km_TLS | C2 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| idn_side_0_3km_MYS | C2 | 19 | 10 | 1 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_PNG | C2 | 29 | 1 | 0 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_TLS | C2 | 26 | 4 | 0 | 0 | 0 | 0 | 0 |
| offshore_0_2km | C2 | 6 | 0 | 0 | 0 | 11 | 13 | 0 |
| onshore_0_3km | C2 | 23 | 5 | 2 | 0 | 0 | 0 | 0 |
| foreign_side_0_3km_MYS | C4 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| foreign_side_0_3km_PNG | C4 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| foreign_side_0_3km_TLS | C4 | 0 | 0 | 0 | 0 | 0 | 30 | 0 |
| idn_side_0_3km_MYS | C4 | 19 | 11 | 0 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_PNG | C4 | 29 | 1 | 0 | 0 | 0 | 0 | 0 |
| idn_side_0_3km_TLS | C4 | 26 | 4 | 0 | 0 | 0 | 0 | 0 |
| offshore_0_2km | C4 | 6 | 0 | 0 | 0 | 0 | 24 | 0 |
| onshore_0_3km | C4 | 23 | 5 | 2 | 0 | 0 | 0 | 0 |

## 8. Sensitivity analysis (A / C2 unless stated; changes in **class**, not errors)
Development:

| Change | cases | class changed | % | Indonesian-claim flipped | province code changed |
|---|---|---|---|---|---|
| E_legacy38+NE10v5.0.0 vs A (config C2) | 426 | 0 | 0.0% | 0 | 0 |
| F_legacy38+NE10_IDN_POV vs A (config C2) | 426 | 0 | 0.0% | 0 | 0 |
| G_legacy38(buffer0)+NE10 vs A (config C2) | 426 | 0 | 0.0% | 0 | 0 |
| L1_source_legacy38_vs_NEadmin1 (L2 NE10, config C2) | 426 | 48 | 11.3% | 6 | 94 |
| coordinate perturbation 100 m (random bearing, seeded; A, C2) | 426 | 7 | 1.6% | 4 | 13 |
| coordinate perturbation 1000 m (random bearing, seeded; A, C2) | 426 | 58 | 13.6% | 33 | 35 |
| coordinate perturbation 500 m (random bearing, seeded; A, C2) | 426 | 27 | 6.3% | 13 | 24 |
| resolution_NE10_vs_NE50 (L1 legacy, config C2) | 426 | 58 | 13.6% | 36 | 14 |
| tolerance_C0_vs_C2 (A) | 426 | 127 | 29.8% | 0 | 0 |
| tolerance_C2_vs_C4 (A) | 426 | 15 | 3.5% | 0 | 0 |

Acceptance:

| Change | cases | class changed | % | Indonesian-claim flipped | province code changed |
|---|---|---|---|---|---|
| E_legacy38+NE10v5.0.0 vs A (config C2) | 339 | 0 | 0.0% | 0 | 0 |
| F_legacy38+NE10_IDN_POV vs A (config C2) | 339 | 0 | 0.0% | 0 | 0 |
| G_legacy38(buffer0)+NE10 vs A (config C2) | 339 | 0 | 0.0% | 0 | 0 |
| L1_source_legacy38_vs_NEadmin1 (L2 NE10, config C2) | 339 | 39 | 11.5% | 9 | 76 |
| coordinate perturbation 100 m (random bearing, seeded; A, C2) | 339 | 4 | 1.2% | 1 | 11 |
| coordinate perturbation 1000 m (random bearing, seeded; A, C2) | 339 | 43 | 12.7% | 23 | 24 |
| coordinate perturbation 500 m (random bearing, seeded; A, C2) | 339 | 20 | 5.9% | 11 | 18 |
| resolution_NE10_vs_NE50 (L1 legacy, config C2) | 339 | 45 | 13.3% | 30 | 16 |
| tolerance_C0_vs_C2 (A) | 339 | 104 | 30.7% | 0 | 0 |
| tolerance_C2_vs_C4 (A) | 339 | 9 | 2.6% | 0 | 0 |

* **Resolution (NE 10m -> 50m):** 58 (13.6%) / 36 development / 45 (13.3%) / 30 acceptance (class changed / Indonesian-claim flipped); main transitions (dev): COASTAL_AMBIGUOUS -> FOREIGN_LAND: 15; COASTAL_AMBIGUOUS -> IDN_LAND_NEAR_PROVINCE: 4; COASTAL_AMBIGUOUS -> IDN_LAND_UNASSIGNED: 2; COASTAL_AMBIGUOUS -> IN_PROVINCE: 9; COASTAL_AMBIGUOUS -> WATER_UNSPECIFIED: 4; FOREIGN_LAND -> WATER_UNSPECIFIED: 1; IDN_LAND_NEAR_PROVINCE -> COASTAL_AMBIGUOUS: 9; IDN_LAND_NEAR_PROVINCE -> WATER_UNSPECIFIED: 2; IDN_LAND_UNASSIGNED -> WATER_UNSPECIFIED: 3; IN_PROVINCE -> COASTAL_AMBIGUOUS: 5; WATER_UNSPECIFIED -> COASTAL_AMBIGUOUS: 2; WATER_UNSPECIFIED -> IDN_LAND_NEAR_PROVINCE: 1.
* **Province source (legacy 38 -> Natural Earth 33):** 48 (11.3%) / 6 development; the layer change moves `IDN_LAND_NEAR_PROVINCE` points to `IN_PROVINCE` because Natural Earth's admin-1 has no coverage gaps.
* **Dataset version (Natural Earth 5.0.0 vs 5.1.1) and Indonesia point-of-view variant:** **0 changes** (the Indonesian polygon is identical, provenance document). **Repair method of the two invalid legacy geometries (`make_valid` vs `buffer(0)`): 0 changes.**
* **CRS and transformation:** a copy of the legacy file in EPSG:3857, with or without a `crs` member, and a copy with swapped axes were each **refused**: the validator returns `FAIL` (`UNKNOWN_OR_UNSUPPORTED_CRS` / `ASSUMED_BUT_COORDINATES_OUT_OF_RANGE`) and the layer builder raises `LayerBuildError` (coordinates outside lon/lat range); a layer provenance with a CRS other than EPSG:4326 is refused; the **raw** legacy file (2 invalid geometries) is refused until repaired (MEASURED, also tested synthetically in `tests/test_geo_crs_sensitivity.py`). **A datum shift cannot be measured without a second datum realisation; the coordinate perturbation below is its stand-in.**
* **Coordinate perturbation** (each case moved by a fixed distance in a seeded random bearing; equivalent to a coordinate or datum error of that size): 100 m: 1.6% of cases change class (development) / 1.2% (acceptance); 500 m: 6.3% / 5.9%; **1000 m: 13.6% / 12.7%**, with 33 / 23 Indonesian-claim flips; at 1 km, 46 of the 58 class changes (development) and 38 of the 43 (acceptance) involve `COASTAL_AMBIGUOUS`, the rest are direct moves between `IN_PROVINCE`, `IDN_LAND_NEAR_PROVINCE` and `IDN_LAND_UNASSIGNED`. The 2 `UNKNOWN -> WATER_UNSPECIFIED` changes are an artefact: shifting the invalid coordinate (0, 0) makes it a valid sea point. The change concentrates in the coastal, small-island and border-band categories (per-category percentages are in the JSON reports).
* **Tolerance:** C0 -> C2 changes 29.8% of development cases (55 `COASTAL_AMBIGUOUS -> WATER_UNSPECIFIED`, 40 `FOREIGN_LAND -> COASTAL_AMBIGUOUS`, 32 `IDN_LAND_UNASSIGNED -> IDN_LAND_NEAR_PROVINCE`) with **0** Indonesian-claim flips; C2 -> C4 changes 3.5%.
* **Points near a boundary:** the 1 km perturbation and the stress bands are the near-boundary tests; both show the instability sits in the abstain class first.

## 9. What these results do NOT show
1. **No real-world accuracy.** There is no independent field truth. The scored truth is a Natural Earth attribute (same producer as the land layer) or a 50 km sea margin; the only truly "hard" cases (coast, small islands, borders) are either author expectation (UNKNOWN) or unscored.
2. **No pass.** The acceptance set is held out from the same sources, small, and mostly easy; it has no land-border place and 3 small islands.
3. **No tolerance, no layer and no production rule is chosen** by these numbers.
4. 0 false assignments in a set of 142 / 78 mostly easy cases is **not** a rate for Indonesia's coastlines.
5. Antimeridian, maritime jurisdiction (L3), water mask (L4) and Natural Earth at other versions than listed were not evaluated on real data.
