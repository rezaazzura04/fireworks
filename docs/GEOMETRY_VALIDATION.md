# Geometry validation tooling (P3.2a)

Modules: `backend/geo/geometry_validation.py` (library) and `backend/scripts/validate_geometry.py` (command line). Written 2026-11-02. Depends on the standard library and shapely. **No boundary dataset is bundled or downloaded**; the tool analyses a file the caller supplies. It is not used by the application.

## 1. What it guarantees
* **Read-only on the source:** the input file is opened for reading only; its bytes and modification time are unchanged (tested).
* **Original and repair are separate:** the report states the validity of the **original** geometry and, for an invalid one, a separate `repair` object. A repaired geometry never replaces the original in the report.
* **Reproducible:** the JSON report has sorted keys, no timestamps, no absolute paths (base name + SHA-256 of the input), rounded areas. The same input and options give the same bytes (tested).
* **Never writes next to the source:** the optional repaired copy goes to a **separate** output directory (refused when it equals the source's directory, refused when the target exists, atomic write, no `.partial` left on failure). `--report` refuses the source path.

## 2. Command line
```
cd backend
python -m scripts.validate_geometry PATH.geojson --name-prop PROVINSI [--code-prop KODE_PROV] [--expected-features 38]
        [--max-area-change-pct 0.1] [--require-declared-crs] [--report OUT.json] [--repaired-output-dir DIR]
```
| Exit code | Meaning |
|---|---|
| 0 | every check passed (warnings are allowed) |
| 1 | at least one check failed (`FAIL`) |
| 2 | the input cannot be analysed (unreadable, not UTF-8 JSON, not a FeatureCollection) or an output path is unsafe |

## 3. What the report contains
| Field | Content |
|---|---|
| `counts` | features, vertices, geometry types, invalid, empty/null, repaired |
| `crs` | declared name, status, datum assumption. Statuses: `DECLARED_WGS84_LONLAT`, `ASSUMED_WGS84_LONLAT` (no `crs` member; RFC 7946 default; **the datum is an assumption**), `ASSUMED_BUT_COORDINATES_OUT_OF_RANGE`, `DECLARED_WGS84_BUT_COORDINATES_OUT_OF_RANGE`, `UNKNOWN_OR_UNSUPPORTED_CRS` (reproject outside the engine first) |
| per feature | name, name resolution (`province_codes`), file code (reported, never trusted), geometry type, empty / null / unreadable, vertices, validity, `invalid_reason` (shapely text) and `problem_kind` (for example `Self-intersection`, `Ring Self-intersection`) |
| `repair` (invalid features only) | method (`shapely.make_valid`), result type, polygonal parts kept, non-polygonal parts dropped (count), `repaired_valid`, vertices, `area_original_km2`, `area_repaired_km2`, `area_change_pct`, `exceeds_max_area_change` |
| `duplicates` | geometry groups (identical normalised geometry), duplicate normalised names, duplicate resolved codes, duplicate codes in the file |
| `file_codes_that_disagree_with_the_mapping` | features whose file code differs from the code the name mapping gives |
| `checks` | `PASS` / `WARN` / `FAIL` per check (below) |

Area is **equal-area km2 on the WGS84 authalic sphere** (Lambert cylindrical equal-area: x = R·lon, y = R·sin(lat)). For an **invalid** polygon the "original" area is the plain shoelace result of the stored rings; it is reported only to measure the change caused by the repair. An equal-lobes bow-tie has an original area of 0 and therefore an **undefined** percentage (`area_change_pct: null`), which counts as exceeding the limit.

## 4. Checks
| Check | Fails when | Level |
|---|---|---|
| `crs_supported` | CRS unknown / unsupported, or coordinates outside lon/lat range | FAIL |
| `crs_declared` | (`--require-declared-crs`) no `crs` member | FAIL with the flag, otherwise WARN |
| `no_empty_or_null_geometry` | an empty, null or unreadable geometry | FAIL |
| `all_geometries_valid` | any original geometry invalid | WARN (the repair is reported) |
| `repairs_successful` | a repair is still invalid or empty | FAIL |
| `repair_area_change_within_limit` | \|area change\| > limit, or undefined | FAIL |
| `no_duplicate_geometries` | two features with the same normalised geometry | FAIL |
| `no_duplicate_names`, `no_duplicate_resolved_codes`, `all_names_resolve_to_one_province` | (with `--name-prop`) duplicate, ambiguous, unknown or missing names | FAIL |
| `no_duplicate_codes_in_file` | (with `--code-prop`) repeated file codes | WARN |
| `feature_count` | (with `--expected-features`) count differs | FAIL |

**Parameter status:** `--max-area-change-pct` defaults to **0.1**, the *candidate* of the P3.1 design (section 9). It is a parameter shown in `--help`, **not an adopted production threshold**; the value used is recorded in the report.

## 5. Conversion
`--repaired-output-dir DIR` writes `DIR/<stem>.repaired.geojson`, a copy in which each **invalid** polygonal feature is replaced by its repair (properties preserved, other features untouched). It refuses if a feature cannot be repaired to a valid polygonal geometry. **Not implemented:** reading shapefile / geodatabase / GeoPackage and reprojection (they need libraries that are not in the pinned set; a file in another CRS must be reprojected to EPSG:4326 outside the engine). This is a documented gap, not a silent omission. The release builder keeps excluding `backend/data/boundaries/*.geojson` / `*.json`; a converted file must not be committed.

## 6. What the tool does not do
It does not judge whether a dataset is the right one, current, authoritative or licensed; it does not decide a province boundary is correct; it does not check coastline generalisation (see `docs/GEOGRAPHIC_BENCHMARK.md`). A `PASS` means the **structural checks above** passed.

## 7. Tests (`tests/test_geo_geometry_validation.py`, SYNTHETIC GeoJSON only)
Valid polygon, valid MultiPolygon, self-intersection (`Self-intersection`), equal-lobes bow-tie (undefined area change), unequal-lobes bow-tie (area change over the limit fails), a tiny self-intersection (area change below the limit passes), empty and null geometry, unreadable geometry, unknown / unsupported / declared / assumed CRS, projected coordinates without a CRS, duplicate features / names / codes, ambiguous and unknown names, legacy-code disagreement, expected feature count, byte-for-byte reproducible report, CLI exit codes with the source untouched, safe output directory handling and no partial file after a simulated I/O failure.
