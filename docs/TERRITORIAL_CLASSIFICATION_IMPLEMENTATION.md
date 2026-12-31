# Territorial classification: implementation (P3.2a)

Written 2026-11-02. Implements the engine of `docs/TERRITORIAL_CLASSIFICATION_DESIGN.md` as a **pure library**. **Not wired into anything:** no migration, no ingest hook, no API, no frontend, no backfill, no KPI change. It does not read or write observations. Results below that come from the test suite are **SYNTHETIC**; nothing here claims real-world geographic accuracy.

## 1. Architecture
```
backend/geo/                      (stdlib + numpy + shapely only; imports nothing from app/)
  province_codes.py   name -> Kemendagri code (SECONDARY table, ambiguity statuses)           docs/PROVINCE_CODE_MAPPING.md
  geodesy.py          Vincenty inverse on WGS84; point -> geometry distance in metres
  layers.py           four DISTINCT layer types + provenance + LayerSet
  territory.py        Parameters, Classification, classify_point, classify_batch               <- the engine
  geometry_validation.py                                                                         docs/GEOMETRY_VALIDATION.md
  benchmark.py, benchmark_cases.py, synthetic.py                                                 docs/GEOGRAPHIC_BENCHMARK.md
backend/scripts/validate_geometry.py, geo_benchmark.py   (command-line wrappers)
```
Independence is tested (`tests/test_geo_independence.py`): static imports, a clean subprocess with an audit hook (no application, database, network or secret-file access), decoy `.env` / database / backup left byte-identical, and no use of `geo` by `app/` or the older scripts.

## 2. The four layers (separate types, never interchangeable)
| Layer | Type | Answers | Supplied by |
|---|---|---|---|
| L1 | `ProvinceLayer` | which administrative province polygon contains the point | caller (BIG target; the legacy file for development). Province **codes come from the name mapping**, never from the file |
| L2 | `LandLayer` | is the point on land, and on which country's land | caller (a Natural Earth extract is the P3.1 candidate; **not bundled, not downloaded here**) |
| L3 | `MaritimeLayer` | which maritime zone (optional) | caller; **no constructor from province polygons exists** |
| L4 | `WaterMaskLayer` | water at a finer scale than L2 (optional) | caller |

Every layer has mandatory provenance (`source`, `crs` = EPSG:4326, `datum`, `licence_status`; `UNKNOWN` is a legal value, an omitted one is not), a content hash, and a version `Lx:<label>:<12 hex>`. Invalid, empty, out-of-range and antimeridian-crossing geometries are refused at build time (repair them first with the validation tool). `LayerSet.version_with(parameter_fingerprint)` = hash(layer versions + parameters).

## 3. Input and output
`classify_point(lat, lon, layers, params, *, expected_layer_versions=None) -> Classification` (frozen dataclass, `to_dict()` is JSON-safe).

| Field | Meaning |
|---|---|
| `territory_class` | one of the seven classes |
| `precedence_step`, `reasons` | the step (S1-S7) that decided and the evidence names |
| `province_code`, `attribution_method` | set **only** by polygon containment (`polygon`); otherwise `None` / `none` |
| `nearest_province_code`, `nearest_province_distance_m`, `second_province_*` | evidence, metres on the WGS84 ellipsoid; never an assignment |
| `country_code`, `land_flag` | from L2 (`land_flag` `None` = not determined) |
| `ambiguity_reason`, `unknown_reason` | why a conservative class was returned |
| `flags` | `on_boundary`, `polygon_over_water`, `polygon_over_water_far`, `polygon_over_water_unclassified`, `province_not_assigned_by_tolerance`, `tolerance_unset:*`, `maritime_zone_not_evaluated` |
| `maritime_zones` | `None` = L3 not evaluated; `()` = evaluated, no zone covers the point |
| `evidence` | covering provinces, countries, distances, water-mask result |
| `rules_version`, `layer_set_version`, `layers`, `parameters` | provenance of the run: rule version, layer-set version, per-layer (role, version, label, licence status), parameter values |

## 4. Precedence (first match wins; tested step by step)
| Step | Condition | Result |
|---|---|---|
| S1 | invalid coordinates (non-number, bool, NaN, inf, \|lat\|>90, \|lon\|>180, exactly (0, 0)) | `UNKNOWN(invalid_coordinates)` |
| S2 | L1 or L2 missing; an expected layer missing; a layer version differs from `expected_layer_versions` | `UNKNOWN(layer_unavailable:Lx \| layer_version_mismatch:Lx)` |
| S3 | the point is on land of several countries in L2 | `COASTAL_AMBIGUOUS(land_layer_overlap)` |
| S4 | one or more L1 polygons cover the point (boundary-inclusive) | L2 domestic: `IN_PROVINCE` (lowest code on a shared edge, flag `on_boundary`); L2 domestic and L4 water: `COASTAL_AMBIGUOUS(land_water_layer_disagreement)`; L2 no land: `IN_PROVINCE` + `polygon_over_water*` flag; L2 foreign: `COASTAL_AMBIGUOUS(border_disagreement)` |
| S5 | not in a province, L2 domestic land | L4 water: `COASTAL_AMBIGUOUS(land_water_layer_disagreement)`; nearest province within `t_land_m` and second at least `t_gap_m` farther: `IDN_LAND_NEAR_PROVINCE`; within `t_land_m` but not separated: `COASTAL_AMBIGUOUS(province_tie)`; otherwise (or `t_land_m` unset): `IDN_LAND_UNASSIGNED` |
| S6 | not in a province, L2 foreign land | domestic land within `t_border_m`: `COASTAL_AMBIGUOUS(border)`; otherwise `FOREIGN_LAND` (never an Indonesian class, whatever the parameters) |
| S7 | not in a province, L2 no land | `t_coast_m` unset: `COASTAL_AMBIGUOUS(shoreline_tolerance_unset)`; nearest province or L2 land within `t_coast_m`: `COASTAL_AMBIGUOUS(shoreline)`; otherwise `WATER_UNSPECIFIED` (+ L3 zone labels only if L3 is supplied) |

## 5. Parameters (NOT DECIDED)
| Parameter | Default | When unset |
|---|---|---|
| `t_land_m` | **none** | `IDN_LAND_NEAR_PROVINCE` never occurs (`IDN_LAND_UNASSIGNED` with flag) |
| `t_gap_m` | **none** | mandatory whenever `t_land_m` is set |
| `t_border_m` | **none** | exact comparison (foreign land stays `FOREIGN_LAND`) |
| `t_coast_m` | **none** | nothing is ever called water: `COASTAL_AMBIGUOUS(shoreline_tolerance_unset)` |

**The 3 km figure of the P3.1 design is not in the engine.** It appears only as an explicit test input (`tests/geo_fixtures.py`, labelled not adopted) and the synthetic benchmark uses `TEST_ONLY_PARAMETERS`. The values of all four parameters remain **undecided** until a real, independent benchmark exists (P3.2b or later). A parameter set has a fingerprint (`pf-...`), recorded in every result through the layer-set version.

## 6. Deliberate differences from the P3.1 design sketch
1. **No province by tolerance.** The sketch allowed `attribution_method = tolerance`. The P3.2a rules forbid assigning a province just because a point is near a polygon, so `IDN_LAND_NEAR_PROVINCE` reports the nearest province as **evidence** and leaves `province_code` empty. Assigning by tolerance is a P3.2b decision that needs approval.
2. **Unset tolerance means abstain, not zero or default** (section 5).
3. **Added S3** (overlapping countries in L2) and the **L4 disagreement** rule; both only make the engine more conservative.
4. S4 with L2 saying *foreign land* is `COASTAL_AMBIGUOUS(border_disagreement)` (as in the sketch); it is never an Indonesian class.

## 7. Distances
Containment is planar in lon/lat (boundary-inclusive, `covers`). Distances are **ellipsoidal (Vincenty, WGS84), in metres**; the nearest point is searched in a local scaled plane (see `geo/geodesy.py` for the method and its stated limits: edges are straight in lon/lat; the reported distance is a true ellipsoidal distance to a real point and can over-estimate the minimum only by a few percent in near-ties). Antimeridian crossing is unsupported. Vincenty's non-convergence raises `GeodesyError`: there is no silent fallback. Performance is not optimised (per-point work scans all features); batch indexing is a P3.2b concern.

## 8. Tests (all SYNTHETIC)
`test_geo_territory.py` (every class, every step, tolerance-edge behaviour, shared edges and 1e-9-degree neighbours, ties, overlaps, L3/L4 separation, missing layers, versions, invalid coordinates, layer build errors, name-mapped codes), `test_geo_territory_properties.py` (seeded random points and parameters: determinism, no mutation, version recording, no false Indonesia near borders, province only by containment, water only beyond the coast tolerance, no silent fallback, L3 never derived from L1, conditional vs flat snap), `test_geo_regression_p31.py` (structural reproductions of every P3.1 case), `test_geo_independence.py`. Bugs the tests found while writing them (both fixed, both have a regression test): a single-feature layer crashed the nearest-two ranking; an expected version of `None` for an absent optional layer was reported as `layer_unavailable`.

## 9. Running the tests (sandbox / any machine with the pinned environment)
```
cd backend
python -m venv .venv ; .venv/bin/pip install -r requirements-dev.txt -c constraints.txt
python -m pytest -q tests/test_geo_*.py            # the P3.2a files
python -m pytest -q                                # the whole suite
FIREWORKS_TEST_ORDER=reverse python -m pytest -q   # or shuffle:42
```
The tests never need a boundary dataset, a database, a `.env` or the network.

## 10. Not done / UNKNOWN
No real layer was run (none is shipped): behaviour on real BIG / Natural Earth / legacy data is **NOT VERIFIED**. Maritime jurisdiction data: none selected, none inferred. Finer land or water masks: none selected. Parameter values: undecided. Province-by-tolerance assignment: not implemented (needs approval). Storage, migration, backfill, API and UI: P3.2b and later.
