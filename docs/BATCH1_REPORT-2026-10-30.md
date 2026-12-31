# Batch 1 report: ingestion quality gate, health index, pinned backend dependencies (2026-10-30)

Base: `indonesia-fire-intelligence-v3-2026-10-29.zip`. Scope was exactly three changes; territorial classification, freshness thresholds, frontend polling and UI were not touched.
All results below are **VERIFIED SYNTHETIC** (fake FIRMS transport, synthetic databases, Linux sandbox, Python 3.12.3). Nothing here was checked against live NASA FIRMS or in a browser.

## 1. Files changed
| File | Why |
|---|---|
| `backend/app/ingest.py` | quality gate: `rejection_ratio`, `exceeds_reject_threshold`, per-product `partial`, run aggregation, `degraded_sources` / `max_reject_ratio` in the ingest result |
| `backend/app/config.py` | `max_reject_ratio` (default 0.10), validated 0..1 (NaN/inf refused), env `MAX_REJECT_RATIO` |
| `backend/app/status.py` | `source_basis`: a product that answered `partial` counts as answered (`active_partial`, not `active_failed`) |
| `backend/app/main.py` | one line: per-product `last_success_at` counts `partial` answers too (otherwise a product with only `partial` runs would read `never_ingested`) |
| `backend/migrations/005_source_time_index.sql` | new: `CREATE INDEX IF NOT EXISTS idx_obs_source_time ON observations (source, acq_datetime_utc)` |
| `frontend/src/api/health.ts` | type only: per-product `last_attempt_status` gains `"partial"` (the backend can now send it). No component, polling or UI change |
| `backend/requirements.txt`, `requirements-dev.txt`, `constraints.txt` (new) | exact pins + full freeze |
| `README.md`, `.env.example`, `docs/WINDOWS_HANDOFF.md` | gate semantics, dependency strategy, install line, migration measurement |
| `backend/tests/test_ingest_quality_gate.py`, `test_migration_005.py`, `test_release_manifests.py` | new tests (see 5) |
| `backend/tests/test_api.py`, `test_firms_data_quality.py`, `test_status_and_scheduler.py` | 5 existing tests adjusted (see 5) |

## 2. Quality-gate semantics
ratio = rejected / (accepted + rejected) per product answer; no rows at all = 0. Strict `>` against `MAX_REJECT_RATIO` (exact rational arithmetic). All rows rejected = failure (unchanged). Valid empty = `ok`. Malformed = `failed` (unchanged). Product `partial` keeps its valid rows; the run is `ok` only if every active product is `ok`, `partial` if some product answered, `failed` if none did. A degraded retired product does not change the run. Full text: README, "Ingestion quality gate".

## 3. Migration
`005_source_time_index.sql`, next in sequence after `004`. Additive, `IF NOT EXISTS`. Tested on a database built from migrations 001-004 with data (rows identical before/after), restarted three times, the SQL file re-run by hand, a fresh database, and query plans before/after. Measured on the same 400,000-row synthetic database: 3 per-product lookups median 34.8 ms -> 0.010 ms, identical answers; file 126.3 -> 144.5 MB (+14%); migration 0.56 s.

## 4. Dependencies
Direct pins: fastapi 0.162.0, uvicorn[standard] 0.54.0, httpx 0.28.1, python-dotenv 1.2.2, shapely 2.2.0, numpy 2.4.4 (imported directly), pytest 9.2.0 (dev). `constraints.txt` = `pip freeze` of a fresh venv (32 lines). Evidence: fresh venv install from the manifests, `pip check` clean, suite passed; a second fresh venv with `-c constraints.txt` produced an identical freeze and the suite passed.

## 5. Tests
Backend, system Python: 473 passed + 6 skipped before the change; 542 passed + 6 skipped after (69 new). Also 542 + 6 in a fresh constrained venv and from the extracted final ZIP. Frontend: `tsc` clean, 111 passed, build OK. `scripts.e2e_smoke` (real uvicorn, synthetic FIRMS): 22/22.
- Defect reproduced: the new 90%-rejected test run against the unmodified V3 code fails (`'ok' == 'partial'`).
- Five existing tests encoded the old behaviour. Two asserted `ok` for 33% rejected rows (`test_api.py::test_ingest_dedup_and_counts`, `test_firms_data_quality.py::test_partial_rejection_keeps_the_good_rows...`): expectation changed to `partial`. Three scheduler/health tests use the shared sample CSV (2 bad rows of 6) and are not about the gate: they now set `max_reject_ratio=1.0` explicitly, assertions unchanged.
- Not run: any test against live NASA, any browser, Windows, Python other than 3.12.3. 6 tests still skip (no province boundary file).

## 6. Compatibility
Response key sets of every GET endpoint and of `POST /api/ingest` compared old vs new on the same clean input: no key removed; `POST /api/ingest` gained `degraded_sources` and `max_reject_ratio`. New *value*: per-product `last_attempt_status` can be `partial`. Database data untouched. Province/boundary endpoints were not exercised (no boundary file).

## 7. Remaining limitations
Default 0.10 is not calibrated on real NASA data. A degraded answer is stored but not vouched for. Freshness thresholds, territorial scope (bounding box), SNPP date and live verification remain open items from the audit. Packaging was checked by name and by content patterns (32-hex strings, key/token assignments, vendor-secret patterns): only obviously synthetic test literals matched.
