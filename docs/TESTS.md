# Test suite guide (backend)

## Provenance: which tests came from where
| Origin | Files | Notes |
|---|---|---|
| **V3 repository** (the suite delivered with the V3 ZIP) | 30 files: `test_analytics`, `test_api`, `test_boundaries`, `test_boundaries_public`, `test_check_config`, `test_concurrency`, `test_config`, `test_dates`, `test_export`, `test_export_streaming`, `test_firms_client`, `test_firms_data_quality`, `test_health_snapshot`, `test_health_state_machine`, `test_ingest_auth`, `test_ingest_rate_limit_busy`, `test_origin_policy`, `test_performance_regressions`, `test_phase4_api`, `test_provinces_integration`, `test_qualification`, `test_reliability`, `test_retirement_semantics`, `test_scripts`, `test_security`, `test_security_hardening_v3`, `test_source_lifecycle`, `test_source_status`, `test_status_and_scheduler`, `test_validation` | None deleted. |
| **Batch 1** (added after the first audit) | `test_ingest_quality_gate`, `test_migration_005`, `test_release_manifests` | `test_release_manifests` lost one test, see below. |
| **Hardening round** (P0/P1: security + hermetic testing) | `test_make_release`, `test_hermetic_environment`, helper `local_data.py` | New. |
| **P2 / P2.1 rounds** (release-builder audit, documentation corrections, NOAA-20 audit tooling, SQLite WAL correctness) | `test_diagnose_source_quality`, `test_diagnose_wal`, `test_geo_docs`; additions inside `test_make_release` (archive integrity, symlinked directories, case collisions, manifest hashes, cleanup, `--verify`) and `test_release_manifests` (SNPP cutoff time and source, handoff layout, no hard-coded counts) | New tests only; no existing test was changed or removed. |

### Changes to tests that already existed (nothing was deleted without a replacement)
| Test | Origin | Change | Why |
|---|---|---|---|
| `test_api::test_ingest_dedup_and_counts`, `test_firms_data_quality::test_partial_rejection_keeps_the_good_rows...` | V3 | expectation `ok` -> `partial` (Batch 1) | they encoded the defect the quality gate fixes (33% rows rejected reported as a clean `ok`) |
| 3 scheduler/health tests in `test_status_and_scheduler` | V3 | `max_reject_ratio=1.0` set explicitly (Batch 1) | the shared sample CSV has 2 bad rows; those tests are not about the gate; assertions unchanged |
| `test_boundaries`, `test_boundaries_public`, `test_qualification` (6 tests marked `needs_real`) | V3 | now opt-in via `FIREWORKS_TEST_REAL_BOUNDARIES=1` | they ran whenever the file existed and one pins the file's SHA-256, so the default result depended on the machine |
| `test_release_manifests::test_install_instructions_in_the_docs_use_the_constraints_file` | Batch 1 | `docs/WINDOWS_HANDOFF.md` is checked only if it exists | a re-packed ZIP without `docs/` failed it |
| `test_release_manifests::test_the_release_tree_contains_no_env_file_database_or_source_map` | Batch 1 | **removed**, replaced by `test_make_release::test_packaging_the_real_projects_source_files_never_ships_secrets_databases_or_backups` | it walked the whole working folder, so it failed whenever `.env`, `fire.db` or a backup legitimately existed; the replacement asserts what the ZIP may contain |
| `test_status_and_scheduler::test_scheduler_config_validation_and_defaults` | V3 | **unchanged** | it failed when a real `backend/.env` existed (it read the developer's configuration); the hermetic fixture fixes the cause, not the test |

## What "hermetic" means here (`tests/conftest.py`, applied to every test automatically)
1. `app.config.BACKEND_DIR` points at an empty temp folder: the real `backend/.env` is not read, and relative `DATABASE_PATH` / boundary paths cannot reach `backend/data`.
2. Every environment variable the application reads (all ALL-CAPS names in `app/config.py`) is cleared first.
3. `os.environ` and the logging redaction state are restored after each test (nothing leaks into the next test, including what `load_dotenv` injects).
4. After each test the real `backend/.env` and `backend/data/*` are compared by name, size and modification time (never opened); a change fails the test.
5. Tests that need your local boundary file are opt-in (`FIREWORKS_TEST_REAL_BOUNDARIES=1`).

`tests/test_hermetic_environment.py` tests these guarantees, partly with polluter/detector pairs that only mean something under a different order.

## Proving order independence
```
set FIREWORKS_TEST_ORDER=reverse            (PowerShell: $env:FIREWORKS_TEST_ORDER = "reverse")
set FIREWORKS_TEST_ORDER=shuffle:42
python -m pytest
```
Test files can also be run one per process: `python -m pytest tests\test_validation.py`.

## Counting without hard-coded numbers
Counts change with every release, so none is written here. `python -m pytest --collect-only -q` lists every test; the last line of `python -m pytest` shows `passed` / `skipped`. Skipped tests are the opt-in boundary tests (`FIREWORKS_TEST_REAL_BOUNDARIES=1`), nothing else.

## P2 additions (what they prove, and what they do not)
* `test_make_release`: every confirmed defect of the previous builder has a regression test (a symlinked *directory* was silently skipped; paths differing only by case were packaged; archives with duplicate members or case collisions were not flagged; the manifest's SHA-256 values were never verified; a stale `.partial` survived a refused build). Each fix was mutation-checked: removing it makes at least one test fail. Windows behaviour: **NOT VERIFIED** (Linux only; two tests skip themselves on file systems that cannot hold the colliding names).
* `test_diagnose_source_quality`: SYNTHETIC databases only. It proves the diagnostic never writes, never creates files (default mode), never runs migrations, imports only the standard library, never opens `.env` or prints environment secrets, labels results as database-derived, and computes the documented statistics correctly on known data. It proves nothing about the distribution of real NASA data.

## P2.1: two tests replaced, and why
`test_diagnose_source_quality` (P2 round) contained two tests that *accepted* the old behaviour: one asserted that content still sitting in a `-wal` file was invisible in immutable mode and only warned about it, the other documented `--live`. They were replaced by `tests/test_diagnose_wal.py`, which asserts the opposite guarantee: committed WAL transactions are never silently ignored (default mode includes them via the backup API; `--mode immutable` refuses instead of reading a stale view), the original's main file and `-wal` stay byte-for-byte identical, a saved snapshot is a self-contained integrity-checked file containing the WAL rows, and snapshots taken while a writer keeps committing are always transactionally consistent. Each guarantee was mutation-checked (stale read, immutable snapshot, leftover partial file, overwriting the source: every mutant is caught). All of it is SYNTHETIC; none of it says anything about your real database.

## P3.2a additions (geographic foundation; all SYNTHETIC)
| File | What it proves | What it does not |
|---|---|---|
| `test_geo_province_codes` | the 38-province table (pinned codes), aliases, former names, ambiguous names, no fuzzy matching, collision detection at import, no entry claimed primary-verified | that any code is official: they are SECONDARY |
| `test_geo_geodesy` | Vincenty against a published reference, symmetry, polygon distance against a brute-force edge search | real coastlines |
| `test_geo_geometry_validation` | the checker on valid / invalid / self-intersecting / empty / multi / unknown-CRS / duplicate / large-repair synthetic GeoJSON, reproducible report, read-only source, safe output directory, exit codes | anything about a real boundary file |
| `test_geo_territory` | every class and every precedence step, tolerance-edge behaviour, ties, overlaps, L3 / L4 separation, missing layers, version mismatch, invalid coordinates, name-mapped codes | real-world behaviour |
| `test_geo_territory_properties` | seeded random points and parameter sets: determinism, no mutation, versions recorded, no false Indonesia near a border, a province only by polygon containment, water only beyond a coast tolerance, no silent fallback, L3 never derived from L1 | the same |
| `test_geo_regression_p31` | structural reproductions of every case documented in P3.1 (Jayapura, Ambon, Bengkulu, Dobo, Wangi-Wangi, Waisai, Sumbawa, Arafura, PNG and Timor-Leste borders, shared edges, ties, invalid coordinates, missing layer) | that the real file behaves that way |
| `test_geo_benchmark` | machinery, protocol (frozen parameters), false-assignment metrics catch deliberately wrong layers, real-world case table labels and pinned coordinates, CLI | any real-world result (none exists) |
| `test_geo_independence` | static imports, a clean subprocess with an audit hook (no application / database / network / secret-file access), decoy `.env` / database / backup untouched, `app/` does not use `geo`, release-builder classification | |
| `test_geo_docs_p32a` | document commitments (tables equal code, nothing claimed verified, no tolerance adopted, ground truth UNKNOWN) | that a document is true |

Two bugs found by these tests while they were written, both fixed with a regression test: a layer with a single feature crashed the nearest-two ranking; an expected version of `None` for an absent optional layer was reported as `layer_unavailable`.
Run only the P3.2a files: `python -m pytest -q tests/test_geo_*.py`. No existing test was changed or removed in P3.2a.

## P3.2a.1 additions (real-world evaluation; machinery tests are SYNTHETIC, the real run is offline)
| File | What it proves | What it does not |
|---|---|---|
| `test_geo_evaluation` | judging rules, confusion matrix, precision / recall, coverage, abstention, province sets, run comparison (hand-computed expectations) | any real result |
| `test_geo_real_world_sets` | the frozen case table (file, development and acceptance hashes, counts, disjoint splits, labels, edition sets, no geometry) and the generator on a synthetic mini reference set (deterministic, read-only, sea points far from land) | that the cases are correct in the world |
| `test_geo_realworld_eval` | the runner protocol (acceptance refused without the frozen hashes, missing files reported NOT AVAILABLE, deterministic, read-only), the fixed grid hash, the documented cases, the perturbation geometry; **opt-in** real-data smoke (`FIREWORKS_GEO_REFDATA_DIR`) | |
| `test_geo_crs_sensitivity` | a Web Mercator copy, swapped axes, a projected provenance CRS and an invalid geometry are refused / flagged | |
| `test_geo_core_unchanged` | application core (`backend/app`, `migrations`, `frontend`, the release builder) byte-identical to the P3.2a baseline; **phase-specific pin** (`tests/pins/core_files_p32a.txt`, replaced deliberately by a phase that changes the core) | |
| `test_geo_docs_p32a1` | the four new documents keep their commitments and quote the shipped result reports | that a document is true |
No existing test was changed except the import-allow-list of `test_geo_independence` (two new scripts, `geo/evaluation.py`, `geo/real_world_sets.py`).

## P3.2a.2 additions (release hygiene, branding, evidence readiness, clean install)
| File | What it proves | What it does not |
|---|---|---|
| `test_release_hygiene_p32a2` | the verifier now REFUSES archives holding `node_modules`, `.venv`, `__pycache__`, `release/`, `dist/`, `.git/`, a data export under `backend/data`, temporary folders, WAL/SHM of every SQLite spelling, service-account files, `.netrc` / `.pypirc`, key stores, `api_key` / `token` files, npm / PyPI / Google / JWT token shapes, an `.npmrc` auth line and ini / yaml / toml credentials; legitimate files are still included; a developer's working tree with local folders still builds; local-only files are never scanned; `.gitignore` covers all of it (via `git check-ignore`). **33 of these 60 tests fail against the P3.2a.1 builder** (the audit gaps, reproduced) | that the builder is complete for unknown threats |
| `test_branding_p32a2` + `frontend/src/test/brand.test.tsx` | FireWorks name, descriptor and tagline in the API, the CSV metadata line, sidebar, header, About, `index.html` (title, description, theme colours, favicon, loading screen), the five SVG assets (well-formed, same flame, mono = one colour), the `ifi-theme` key and every technical identifier unchanged | how it looks in a real browser (NOT VERIFIED) |
| `test_clean_install_check` | the clean-install checker's logic (manifest check, freeze comparison, environment neutralisation, server start / stop incl. grandchild, report, refusal paths, no `.env` read) | a run on Windows (the Windows branch of `stop_tree` is NOT VERIFIED) |
| `test_validate_evidence_points` | the evidence gate: required fields, enums, traceable sources (a place name is never a source), UNKNOWN licence refused, acceptance independence, Natural Earth refused as acceptance truth, leakage by cluster / source record / distance, 50-per-hard-category minimum, CLI exit codes (SYNTHETIC points) | any evidence |
| `test_frozen_p32a1_unchanged` | engine, frozen cases, results, freeze record, geographic documents, migrations and the other backend files are byte-identical to the P3.2a.1 baseline | |
| `test_docs_p32a2` | decision register (nine decisions, all OPEN), acquisition plan (50 per hard category, leakage rules), Windows handoff (nothing claimed for Windows) | that a document is true |
`test_geo_core_unchanged` (P3.2a.1) was REPLACED by `test_frozen_p32a1_unchanged`: its pin also covered the frontend and the release builder, both intentionally changed here. `test_export` and `test_geo_independence` were edited deliberately (CSV metadata line; allow-list of scripts). Frontend: 111 tests before, 130 now.

## P3.2a.3 additions (Windows finding)
`test_geo_independence` was rewritten (harness only; the engine and everything pinned are untouched): the audit hook now records AND blocks `socket.*` / `sqlite3.*` / `subprocess.*` / `os.system`, with one explicit exception (`socket.gethostname`, on Windows, from the standard library's `platform.py`); 24 tests are new (benign probe, every forbidden event still failing and blocked, truth table of the exception, static ban, decoy `.env` / database detection, no false geographic assignment). `test_docs_p32a2` was updated for the new Windows status; `test_docs_p32a3` pins `docs/P3_2A3_WINDOWS_FINDINGS.md`. Totals: Linux 1162 passed + 7 skipped (1169 collected). Expected Windows (INFERRED): 1156 passed + 13 skipped; the 13 are listed in `docs/P3_2A3_WINDOWS_FINDINGS.md`.

## P3.2a.4 additions (second Windows finding)
`test_geo_independence` (47 tests, was 33): the child environment is an allowlist (PYTHONPATH, PATH, and on Windows SYSTEMROOT, with a clear diagnostic when it is missing); a benign `socket.gethostname` event is accepted only with provenance (immediate caller `platform._node` in the standard library's `platform.py`, any number of events, each validated); the hook is installed before anything else and blocks every watched event, with one scoped socket-creation window used only by test scenarios; connect / sendto are proven blocked by real loopback listeners that never receive anything. 21 harness mutants are caught. `test_docs_p32a4` pins `docs/P3_2A4_WINDOWS_FINDINGS.md`; `test_docs_p32a2` follows the handoff's new status rows. Totals: see `docs/P3_2A4_WINDOWS_FINDINGS.md` section 6.
