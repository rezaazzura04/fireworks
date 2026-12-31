# Territorial classification design (P3.2 design, not implemented)

Written 2026-10-31. **Design only: no migration, no code, no boundary data was added.** It builds on `docs/GEOGRAPHIC_DATA_SOURCE_EVALUATION.md`; every number marked MEASURED was computed from the repository's current boundary file, the earlier-uploaded database snapshot (DB-SNAPSHOT; not the live database, no `-wal`), and public-domain Natural Earth 1:10m polygons used as an external yardstick (not ground truth).

## 1. Problem

Today an observation has `province` and `province_ver`. `province IS NULL` with `province_ver` set means only "outside every province polygon". In the snapshot, 12,175 of 35,390 rows (34.4%) are in that state, and they are very different things (MEASURED, 1,961 rows after setting aside the NOAA-20 burst minutes):

| What Natural Earth says is under the point | Share of unattributed non-burst rows |
|---|---|
| Papua New Guinea land | 40.6% |
| **Indonesian land** | **28.3%** |
| Timor-Leste land | 19.7% |
| not on any NE land (sea, or a small island NE omits) | 7.8% |
| Malaysia / Australia / Philippines | 1.9% / 1.2% / 0.5% |

One flag cannot carry that. This document defines a classification that does, **without** inferring maritime jurisdiction from province polygons and **without** treating "no province" as "water" or "foreign".

## 2. Principles

1. **Raw coordinates and NASA fields are never changed.** Classification is derived, versioned and re-computable.
2. **Four different reference layers answer four different questions** (section 3); none is allowed to answer another's question.
3. **Unknown is a first-class answer.** It is never folded into water, foreign or Indonesian.
4. **Evidence travels with the label** (which layers, which versions, which distances), so a label can be audited and reproduced.
5. **Tolerance is conditional, never flat.** A distance snap is applied only where an independent layer says the point is on Indonesian land (section 8).
6. **Province statistics and territorial statistics are separate products.** A province count never silently includes a tolerance-assigned or ambiguous point; it says how it was assigned.
7. Additive storage only; `observations.province` / `province_ver` stay exactly as they are for backward compatibility.

## 3. The four reference layers (never interchangeable)

| Layer | Answers | Candidate (see the evaluation) | Status |
|---|---|---|---|
| **L1 administrative province polygons** | "Which province's administrative polygon contains this point?" | BIG (target), current 38-province file (development) | not cleared for redistribution; user-supplied |
| **L2 land / national territory polygons** | "Is this point on land, and on whose land?" (country code, land flag) | Natural Earth 1:10m admin-0 (public domain) as the initial, coarse layer | bundlable; generalised (omits small islands, ~1:10M) |
| **L3 maritime jurisdiction polygons** (territorial sea, archipelagic waters, EEZ) | "Is this point inside a legally defined maritime zone, and which?" | **none selected**. Must come from the responsible national authority/legal text | **not evaluated; no data; no inference** |
| **L4 water-body / coastline mask** | "Is this point water (sea, lake, river) or land at a finer scale than L2?" | none selected; L2's complement is a coarse stand-in | placeholder |

Province polygons are **administrative land geometry**: MEASURED, they extend about 2.1% of their own area beyond Natural Earth land (generalised coasts), and they say nothing about jurisdiction. **Nothing in this design derives L3 or L4 from L1.**

## 4. Categories

`territory_class` takes exactly one of:

| Class | Meaning | Required evidence (all must hold) |
|---|---|---|
| `IN_PROVINCE` | inside an administrative province polygon | L1 strict containment (boundary-inclusive, section 9); unique province, or deterministic tie-break flagged `on_boundary` |
| `IDN_LAND_NEAR_PROVINCE` | outside every polygon but on Indonesian land, within tolerance of one province | L1 miss; **L2 says Indonesian land at the point**; nearest-province distance <= `T_land`; nearest province unique (second-nearest at least `T_gap` farther) |
| `IDN_LAND_UNASSIGNED` | on Indonesian land, no province polygon within tolerance (omitted island, gap) | L1 miss; L2 says Indonesian land; nearest-province distance > `T_land` |
| `FOREIGN_LAND` | on land of another country | L1 miss; L2 says a different country (country code stored); not within `T_coast` of the Indonesian polygon/coast in a way that makes the two layers disagree (else `COASTAL_AMBIGUOUS`) |
| `WATER_UNSPECIFIED` | not on L2 land (sea, lake, river, **or an island L2 omits**) | L1 miss; L2 land = no; distance to nearest L2 land and nearest province polygon recorded. **Carries no jurisdiction claim.** Sub-labels `IN_TERRITORIAL_SEA`, `IN_ARCHIPELAGIC_WATERS`, `IN_EEZ`, `HIGH_SEAS` exist only when an authoritative L3 is selected and recorded |
| `COASTAL_AMBIGUOUS` | the layers disagree or the point is closer to a boundary than the layers' own uncertainty | any of: within `T_coast` of the L2 coastline and L1/L2 disagree; within `T_border` of a foreign-land polygon and of Indonesian land; nearest-province tie within `T_gap`; point on a boundary; L1 inside but L2 says no land within `T_coast` |
| `UNKNOWN` | classification not possible | a required layer missing or of a mismatched version; invalid or out-of-range coordinates; layer load error. The reason is stored |

*Mapping to the six requested situations:* within an Indonesian province = `IN_PROVINCE`; outside a province but potentially within Indonesian territory = `IDN_LAND_NEAR_PROVINCE`, `IDN_LAND_UNASSIGNED` (and, once L3 exists, a water point inside an Indonesian zone); maritime/water = `WATER_UNSPECIFIED` (+ L3 sub-label); outside Indonesia = `FOREIGN_LAND`; coastal or geometrically ambiguous = `COASTAL_AMBIGUOUS`; unattributed/unknown = `UNKNOWN`.

## 5. Decision procedure (precedence, first match wins)

```
1  if coordinates invalid (NaN, |lat|>90, |lon|>180, or (0,0))              -> UNKNOWN(invalid_coordinates)
2  if a required layer is missing / version mismatch                         -> UNKNOWN(layer_unavailable:<layer>)
3  p  = L1.contains_inclusive(point)                       # strict polygon test, no tolerance
4  c  = L2.country_at(point)                               # country code or None (not on land)
5  if p:
       if c == IDN                                         -> IN_PROVINCE
       if c is None and dist(point, L2 land) <= T_coast    -> IN_PROVINCE + quality metric polygon_over_water (still IN_PROVINCE)
       if c is None                                        -> IN_PROVINCE + quality flag polygon_over_water_far (reviewable)
       if c != IDN                                         -> COASTAL_AMBIGUOUS(border_disagreement)
6  if c == IDN:
       d, nearest, second = L1.nearest_two(point)          # geodesic distances
       if d <= T_land and (second - d) >= T_gap            -> IDN_LAND_NEAR_PROVINCE(nearest, d)
       if d <= T_land                                      -> COASTAL_AMBIGUOUS(province_tie)
       else                                                -> IDN_LAND_UNASSIGNED(nearest, d)
7  if c is a foreign country:
       if dist(point, Indonesian land) <= T_border          -> COASTAL_AMBIGUOUS(border)
       else                                                -> FOREIGN_LAND(country=c)
8  # c is None: not on L2 land
   if dist(point, nearest province polygon) <= T_coast
       or dist(point, L2 land) <= T_coast                   -> COASTAL_AMBIGUOUS(shoreline)
   else                                                     -> WATER_UNSPECIFIED(+ L3 sub-label if L3 exists)
```

Parameters are **versioned configuration, not constants**; their initial values below are candidates **to be validated against an independent benchmark (section 11), not adopted**:

| Parameter | Initial candidate | Basis (MEASURED) |
|---|---|---|
| `T_land` | 3 km | of 555 unattributed observations on Indonesian land, 44% lie within 1 km of a polygon, **90% within 3 km**, 96% within 5 km, median 1.2 km |
| `T_coast` | 1 km | order of the L1/L2 generalisation; **to calibrate** |
| `T_border` | 3 km | 20 Papua New Guinea-land and 14 Timor-Leste-land observations lie within 3 km of an Indonesian polygon |
| `T_gap` | 0.5 km | to calibrate |

Effect of the conditional rule on the same data: a **flat** 3 km snap would have attached 499 Indonesian-land, **20 Papua New Guinea-land, 14 Timor-Leste-land and 85 not-on-land** observations to Indonesian provinces; the conditional rule (step 6 needs L2 = Indonesia; step 7 and 8 never assign a province) recovers the 499 and assigns none of the others (by construction, as measured against the NE yardstick: which is itself imperfect).

## 6. Coordinate reference systems and distances

* **Storage and containment:** all layers are converted **once, outside the application**, to geographic WGS84 (EPSG:4326, lon/lat), and the datum of each source is recorded (BIG data may be referenced to the national datum; the difference to WGS84 is expected to be far below `T_coast` but is **UNVERIFIED** and must be recorded, not assumed away).
* **Containment** is a planar test in lon/lat degrees (topologically exact for valid polygons).
* **Distances** must be **geodesic (WGS84 ellipsoid)**, not "111 km per degree". The current loader's constant is adequate between 11 degrees south and north (2% error in longitude), but a design that will be audited should not rely on it; the 2% matters when `T_*` are calibrated to a kilometre.
* Layers carry `crs`, `datum`, `source_url`, `edition`, `sha256`, `licence_status`, `retrieved_at`, `approved_by`; a **layer-set version** is the hash of the four layer versions plus the parameter set.

## 7. Spatial attribution workflow

1. Ingest stores the raw observation exactly as now (the diagnostic quality fields are in `docs/OBSERVATION_QUALITY_DESIGN.md`).
2. A separate batch job (`classify_territory`, run after ingest and at startup like `attribute_pending`) selects observations whose classification is missing for the **current layer-set version**.
3. For each batch: compute the classes with section 5; write rows to the new table in one atomic transaction; idempotent (unique `(observation_id, layer_set_version)`).
4. A changed layer or parameter creates a **new layer-set version** and a new classification **alongside** the old one (history kept); "current" is the newest complete version; a half-complete version is never shown as current.
5. The batch reports coverage and quality metrics (section 10) per layer-set version into the health endpoint.
6. `observations.province` / `province_ver` continue to be written by the existing code path until the new path has been validated, then the old columns become a derived convenience (a later decision, not part of P3.2).

## 8. Why tolerance is conditional (and what each failure would cost)

* **Without a land mask** the misses on Indonesian land (28.3% of unattributed) are recoverable by distance, but foreign-land (60.3%: PNG 40.6%, Timor-Leste 19.7%) and sea points near coasts would be pulled in too: provincial counts would include neighbouring countries' fires.
* **With a land mask that omits small islands** (L2 is generalised: 99 of 120 islands smaller than 100 km2 are not covered by the polygons, and NE omits some too), a real fire on an omitted island would be labelled `WATER_UNSPECIFIED`. That is why step 8 turns "near a province polygon or near L2 land" into `COASTAL_AMBIGUOUS` instead of "water": **56% of the sea-labelled non-burst rows were within 3 km of a province polygon** (MEASURED), i.e. mostly shoreline.
* Therefore **`WATER_UNSPECIFIED` is reserved for points far from both layers**, and everything near a shoreline is explicitly ambiguous and reported as such.

## 9. Point-on-boundary and numerical handling

* FIRMS coordinates have 5 decimals (about 1 m). A point lying **exactly** on a boundary is improbable but must be deterministic: containment is **boundary-inclusive**; when two provinces share the boundary the **lower official code wins** and the row carries `on_boundary`; a point on the edge of the province/outside boundary is inside.
* Coordinates are used as stored (no rounding before testing). Tests use synthetic geometries where the point lies exactly on an edge, a vertex, and 1e-9 degrees either side.
* Invalid polygons are repaired once, at layer-build time, with a **repair report** (area before and after, as in the current loader), never at lookup time; a repair that changes area by more than a threshold (initial candidate 0.1%) blocks the layer.

## 10. Quality metrics and coverage reporting

**Per layer-set version, per source, per UTC day, reported with definitions:**
`share_by_class` (the seven classes), `share_in_province_by_polygon` vs `by_tolerance`, `unassigned_land_share`, `foreign_land_share`, `ambiguous_share`, `unknown_share` (with reasons), `polygon_over_water_rate` (baseline **0.47%** of attributed rows are on no NE land, MEASURED), distance distributions for tolerance-assigned rows, and the layer facts (uncovered land share: **2.77%** of NE land in the current file; **111 of 264** NE land parts under 5% covered).

**Acceptance targets are not set here**: they are set after the benchmark exists (section 11), because choosing them from the current file would only encode its flaws.

**UI/API wording (design):** "Province attribution: X% of detections inside a province polygon; Y% assigned by shoreline tolerance; Z% on Indonesian land without a province polygon; W% on foreign land; V% over water/unspecified; U% ambiguous; T% unknown." A province's number is shown with its *assigned-by-tolerance* component separately. Raw detection totals are unchanged.

## 11. Benchmark and qualification

The 41 control points are a smoke test (hand-written, one town per province, no small islands). The qualification for a layer set must instead use a **stratified benchmark** with expected classes taken from an independent reference or a documented survey, never adjusted afterwards to make a layer pass: inland towns per province; coastal towns; small-island towns (Sumbawa, Aru, Kei, Tanimbar, Raja Ampat, Natuna, Mentawai, Nias, Wakatobi, Selayar ...); border strips (Kalimantan-Malaysia, Papua-PNG, Timor); open-sea points; lake and river points; points exactly on shared boundaries. Misses are classified by cause (resolution, invalid geometry, CRS, wrong expectation, genuine gap) and reported, as was done for the current file in the evaluation document.

## 12. Edge cases (worked)

| Case | Evidence | Result |
|---|---|---|
| Jayapura city point (-2.53, 140.72) | L1 miss, 2.4 km from Papua; L2 Indonesian land | `IDN_LAND_NEAR_PROVINCE` (Papua, 2.4 km) |
| Ambon (-3.70, 128.18) | L1 miss, 0.1 km from Maluku | `IDN_LAND_NEAR_PROVINCE` (Maluku, 0.1 km); or `IN_PROVINCE` with a finer file |
| Dobo, Aru Islands (-5.77, 134.22) | L1 miss, 4.9 km; L2 land (Indonesia) | `IDN_LAND_UNASSIGNED` with `T_land` = 3 km (nearest Maluku, 4.9 km): visible, not dropped, not forced into a province |
| A fire at lon 141.3 inside the bounding box, on PNG land | L1 miss, 20 such rows are within 3 km of an Indonesian polygon; L2 = PNG | `FOREIGN_LAND(PNG)`; if within `T_border` of Indonesian land: `COASTAL_AMBIGUOUS(border)` |
| Timor-Leste side of the border near Atambua | L1 miss; L2 = TLS | `FOREIGN_LAND(TLS)` |
| Sumbawa coast, 1.5 km outside the generalised polygon | L1 miss; L2 Indonesian land | `IDN_LAND_NEAR_PROVINCE` (Nusa Tenggara Barat) (89 + 25 + 25 rows in the three busiest 1-degree cells are of this kind) |
| NOAA-20 25 Oct cluster in the Arafura Sea (lat -9.5, lon 134.3) | L1 miss; L2 no land; far from both layers | `WATER_UNSPECIFIED`: **no** claim about jurisdiction, **and no claim that it is a real fire**; its data-quality handling is separate (`OBSERVATION_QUALITY_DESIGN.md`) |
| A real fire on a small island that L2 omits, 800 m from its own shore | L1 miss; L2 no land; within `T_coast` of a province polygon or L2 land | `COASTAL_AMBIGUOUS(shoreline)`, not water |
| Point inside a province polygon but L2 says sea, 0.5 km from L2 land | L1 inside; L2 none within `T_coast` | `IN_PROVINCE` + metric `polygon_over_water` (baseline 0.47%) |
| Point exactly on the shared edge of two provinces | L1 inclusive for both | `IN_PROVINCE` (lower official code) + `on_boundary` |
| Point at (0, 0) or NaN | invalid coordinates | `UNKNOWN(invalid_coordinates)` |
| Boundary file missing on a fresh install | layer unavailable | `UNKNOWN(layer_unavailable:L1)`; dashboards say so; nothing is labelled |
| Two provinces within `T_gap` of a coastal point | tie | `COASTAL_AMBIGUOUS(province_tie)` |

## 13. Data model sketch (illustrative; no migration was created)

```
territory_layer_set(layer_set_version PK, created_at, parameters_json, approved_by, status)         -- draft | complete | current | retired
territory_layer(layer_set_version, role[L1|L2|L3|L4], name, source_url, edition, sha256, crs, datum, licence_status, retrieved_at)
observation_territory(observation_id, layer_set_version, territory_class, province_code, attribution_method[polygon|tolerance|none],
                      nearest_province_code, nearest_province_distance_m, country_code, land_flag, ambiguity_reason, unknown_reason, evidence_json, classified_at,
                      PRIMARY KEY (observation_id, layer_set_version))
province_code_map(layer_set_version, name_normalised, official_code, official_name, kepmendagri_edition)
```
`observations` is not altered. API additions are additive (a `territory` block and a coverage endpoint) and leave existing KPIs untouched.

## 14. Test strategy and exit gates

* **Synthetic geometry tests:** squares, islands, holes, shared boundaries, bow-ties repaired at build time, points on edges/vertices/+-1e-9, antimeridian-free (Indonesia has none); every class has at least one test and every precedence step is exercised.
* **Property tests:** idempotence; layer-set version change creates a new classification without altering the old; flat vs conditional tolerance never differ for points on Indonesian land and always differ at borders in the tested direction.
* **No-leak and hermetic tests** as in the existing suite (no `.env`, no local data).
* **Layer-qualification gate** (benchmark of section 11) before any layer set may become `current`.
* **Exit gates for P3.2:** (1) classification table populated for the whole stored data without touching existing columns; (2) coverage report reproducible; (3) the benchmark's misses explained by cause; (4) KPIs and the Fire Map unchanged until a separate, approved UI step; (5) written licence status for every layer that is bundled.
* **Stop conditions:** a layer whose licence is UNKNOWN is requested to be bundled; a repair changes area beyond the threshold; the benchmark shows wrong-province assignments (not misses) above an agreed bound; tolerance parameters are being tuned on the benchmark that is used to accept them.

## 15. Open decisions (none requires local work)

1. Source of L1 (BIG, after terms are confirmed) and the conversion path.
2. Which authoritative L3 maritime layer, if any, is wanted at all (the application can stay with `WATER_UNSPECIFIED`).
3. Acceptance of Natural Earth as the initial L2 and the date by which a finer L2/L4 is wanted.
4. Parameter validation owner and the benchmark's reference.
