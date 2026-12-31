# P3.2a.2 evidence acquisition plan (independent geographic ground truth)

Written 2026-11-06. **Planning only.** Nothing here was downloaded, licensed or purchased; no dataset enters a release until its licence and terms are assessed, and a dataset whose licence is UNKNOWN never ships. Every candidate source below is a *candidate to be assessed*; statements about what a source contains or allows are **NOT VERIFIED** until the assessment step is done and recorded in `docs/GEOGRAPHIC_DATA_PROVENANCE.md` style. Companion: `docs/P3_2A2_DECISION_REGISTER.md`.

## 1. Why this is needed
The frozen P3.2a.1 evaluation could not declare a pass: its truth is a Natural Earth attribute (same producer as the land layer), a 50 km sea margin, or self-reference; its acceptance set has no land-border place and 3 small islands; coastal, small-island and border cases have no independent ground truth. Acceptance can be decisive only on **traceable, independent, licensed** points.

## 2. Minimum evidence target (owner's requirement)
**At least 50 independent acceptance points in each hard category: coastal, small islands, land borders, provincial borders** (so at least 200), plus development points for exploration (suggested at least 30 per category so that parameter exploration does not use acceptance points; not a requirement). Non-hard categories (inland, sea, foreign land) are welcome but do not count toward the 50.

## 3. Required fields of every point (`docs/templates/independent_evidence_points_template.csv`)
| Field | Meaning / rule |
|---|---|
| `point_id` | stable, unique |
| `split` | `development` or `acceptance` (frozen before any engine run, section 6) |
| `category` | `coastal`, `small_island`, `land_border`, `provincial_border` (hard) or `inland`, `sea`, `foreign_land` |
| `place_name` | optional label only; **never** the basis of acceptance |
| `latitude`, `longitude` | WGS84 decimal degrees, from the cited source record |
| `coordinate_uncertainty_m`, `coordinate_quality` | stated or estimated uncertainty in metres; `SURVEYED`, `OFFICIAL_REGISTER`, `GAZETTEER_PRECISE`, `APPROXIMATE` |
| `expected_country` | ISO 3166-1 alpha-3 |
| `expected_admin_parent_code` | official two-digit province code (the mapping table, SECONDARY until the primary decree is read) for Indonesian land; empty otherwise |
| `truth_class` | `IDN_LAND`, `FOREIGN_LAND`, `WATER` |
| `cluster_id` | the unit that must not straddle splits (island, village, border segment) |
| `coordinate_source_id` / `_record` / `_version` | the dataset, a followable identifier or URL of the record, its version |
| `truth_source_id` / `_record` / `_version` | the same for the country / parent claim (may differ from the coordinate source) |
| `retrieval_date` | YYYY-MM-DD, not in the future |
| `licence_terms_id`, `licence_status` | the recorded terms; `CLEAR_REDISTRIBUTABLE`, `CLEAR_INTERNAL_ONLY` (usable, never bundled), `UNKNOWN` (rejected) |
| `independence_class` | `INDEPENDENT_OF_LAYERS_UNDER_TEST`, `SAME_PRODUCER_AS_LAYER`, `SELF_REFERENCE`, `UNKNOWN`; only the first is acceptable for acceptance |
| `notes` | anything else |

**A point is never accepted because a place name matches.** The coordinate and the country / parent must each come from a followable source record, with version, retrieval date and recorded terms. A place name alone, or a name equal to the place name, is refused by the validator.
**The validator:** `python -m scripts.validate_evidence_points POINTS.csv` (offline; refuses missing fields, bad enums, (0,0), unfollowable sources, UNKNOWN licence, non-independent or Natural Earth acceptance sources, leakage, and fewer than 50 independent acceptance points per hard category; tested on synthetic data in `tests/test_validate_evidence_points.py`). It cannot judge whether a source is right; it makes the plan's rules mechanical.

## 4. Sources to acquire (each: purpose, candidates, assessment, done when)
Status of every item: **NOT STARTED**.

**1. BIG official provincial boundaries and written terms.** Purpose: the intended primary L1 source (D4). Candidates: BIG's national geospatial portal and base-map products (Rupa Bumi Indonesia); whether a 38-province layer is offered, in what form and under which terms is **UNKNOWN**. Assessment: written request to BIG for the layer and its usage / redistribution terms (P3.1 recorded that Perpres 11/2021 treats BIG as holder of copyright in basic geospatial information; article numbers not re-verified). Done when: terms received in writing and recorded; layer version, CRS, date, feature count, 38 provinces confirmed; codes compared with the primary Kemendagri decree.

**2. BPS administrative boundary references.** Purpose: second official reference, only if the terms are clear. Candidates: BPS statistical-area boundary maps (P3.1 found them available on request under a usage agreement, from a search snippet; the terms page blocks automated access: **UNKNOWN**). Done when: terms read by the owner and recorded; otherwise the item is closed as "not usable".

**3. Fine coastline dataset.** Purpose: replace the 1:10,000,000 coastline for coast and small-island evaluation (D3, D6). Candidates (licences **NOT VERIFIED**): BIG base-map coastline; OpenStreetMap-derived coastline (share-alike terms need review before any redistribution); other global shoreline products. Assessment: licence, version, resolution, island coverage (do small islands exist?), agreement with Natural Earth 10m. Done when: one source chosen on evidence, licence recorded, comparison on the frozen stress bands run (a new, separately labelled evaluation).

**4. Independent land / country dataset.** Purpose: a second land and country source not from Natural Earth, to measure source disagreement and to avoid circular truth. Candidates (licences **NOT VERIFIED**): geoBoundaries (its LFS files were not retrievable from the sandbox in P3.2a.1), OCHA / HDX common operational datasets, national mapping agency layers, OpenStreetMap extracts. Done when: licence recorded, bytes hashed, loaded in the validator for the engine's layers, disagreement with Natural Earth quantified.

**5. Independent gazetteer or survey points with administrative parent.** Purpose: the 200+ points of section 2. Candidate families per category (all **NOT VERIFIED**; each needs the assessment of section 5):
* *coastal / small islands:* the island recapitulation annex of the Kemendagri decree on codes, regional administration data and islands (reported to list islands with names and parents; coordinates present or not is UNKNOWN); BIG gazetteer of toponyms; port and lighthouse registers of the transport authority; Wikidata / GeoNames records (open licences claimed by those projects; coordinate quality varies; per-record check required).
* *land borders:* boundary-pillar and border-post coordinates in official border-agency publications and treaty documents with Malaysia, Papua New Guinea and Timor-Leste.
* *provincial borders:* boundary-point coordinates in the ministerial regulations that fix provincial and regency boundaries.
Done when: >= 50 acceptance and >= 30 development points per hard category pass the validator, each with a followable source record.

**6. Official Natural Earth CDN package for byte verification (D9).** Purpose: turn "official GitHub repository" into a verified statement. Procedure (read-only, no secrets), to run on a machine that can reach the CDN: download the shapefile zips named in `GEOGRAPHIC_DATA_PROVENANCE.md` from the official downloads page, record their SHA-256, then compare **geometry content** with the GeoJSON files used (feature counts, and a hash of the normalised coordinates per feature); a byte comparison of a zip against a GeoJSON is meaningless. Done when: the comparison is recorded as identical / different, with the differing features listed.

**7. Independent small-island, coastal, land-border and provincial-border cases.** This is item 5 organised by category; see section 6 for how to build and freeze them.

## 5. Assessment checklist for any source (before download beyond a sample)
1. Who produced it; what is the primary page of its terms (copy of the text and the URL, date read). 2. May it be used for evaluation; may it be redistributed in a release (**default: no**); is attribution or share-alike required. 3. Version, date, CRS, datum, resolution or scale. 4. Is it independent of Natural Earth and of the layers under test (different producer and different lineage)? 5. Coverage of the hard categories (small islands, borders). 6. How will each point's record be followed back (stable identifier or URL)? 7. Record all of it in a provenance document; `UNKNOWN` stays `UNKNOWN`.

## 6. Preventing data leakage between development and acceptance
1. **Split by cluster, not by point:** every point has a `cluster_id` (island, village, border segment); a cluster belongs to exactly one split. The validator refuses a cluster present in both.
2. **Split by source record:** the same coordinate or truth source record may not appear in both splits (validator).
3. **Distance buffer:** no acceptance point within the leakage radius of a development point (validator; default 1000 m, a data-hygiene proposal, stated in every report).
4. **Source hold-out where possible:** prefer acceptance points from a source (or source family) that supplied no development points.
5. **Never the layers under test as truth:** Natural Earth (and any layer the engine is evaluated on) may not be the coordinate or truth source of an acceptance point (validator). The same producer may not provide both layer and acceptance truth.
6. **Selection before engine output:** points are chosen from the source by a written rule, never by looking at what the engine returns; a failing point is never moved to development.
7. **Freeze:** write the case file, record its SHA-256 and the parameter grid's, commit both, **then** run development exploration; run acceptance once with the frozen hashes (the existing runner protocol); any later change is a changelog entry and a new freeze, not a silent edit.
8. **No tuning on acceptance:** parameters are explored on development only; acceptance results are reported for every configuration, none selected by them.
9. **Report both splits per category with counts**, including abstentions and false assignments by type.

## 7. Work plan and ownership
| Step | What | Who | Gate |
|---|---|---|---|
| 1 | BIG written request (item 1); BPS terms read (item 2) | owner | terms in writing |
| 2 | Source assessments (section 5) for items 3-5 | assistant proposes, owner approves licences | recorded provenance |
| 3 | Build the point files with the template; run the validator | assistant (sandbox) | validator PASS |
| 4 | CDN byte verification (item 6) | owner runs the download on a machine with access; assistant compares | recorded result |
| 5 | Freeze, run development, run acceptance once | assistant | frozen hashes; protocol refusals intact |
| 6 | Decision review (the register) | owner | owner writes APPROVED / REJECTED / DEFERRED |

## 8. Risks
Sources with usable licences may not have enough points in a hard category (then the category stays under-represented and no pass can be claimed for it); points from open crowd-sourced records vary in quality (use `coordinate_quality` honestly); BIG's answer may take long or restrict use; assembling points by hand invites selection bias (rule 6 and the validator mitigate, they do not remove it).

## 9. What this plan does not do
No download, no licence decision, no engine change, no tolerance, no migration, no P3.2b.
