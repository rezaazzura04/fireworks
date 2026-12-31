# Indonesia Fire Intelligence: audit and hardening v3

Date of work: 29 Oct 2026. Environment: the assistant's Linux sandbox (Python 3.12.3, Node via npm, **no browser, no route to NASA**). Nothing was run on the maintainer's laptop. Labels used: **VERIFIED SYNTHETIC** (automated tests with fake FIRMS transports / seeded databases / mocked MapLibre / injected clock), **VERIFIED LIVE** (against NASA), **NOT RUN**, **INCONCLUSIVE**. Nothing in this report is VERIFIED LIVE.

## 1. Executive summary

- **Fixed (6 confirmed defects, each with a regression test that was shown to fail without the fix):** all-products-retired run reported as clean `ok`; `/api/health` used two clock readings and the clock could not be injected; CSV header detection refused a reordered but complete header; duplicated CSV column names were silently accepted; `FIRMS_BASE_URL` accepted credentials/query/fragment; the state machine and `source_basis` were undocumented.
- **Already correct, now pinned by tests (no code change needed):** bounded retries and `Retry-After` handling, redirects not followed, key scrubbing, idempotent re-ingest, late-arriving rows, proxy headers never trusted, remote ingest requires a token, province validation, frontend polling / stale-response handling / timer cleanup, wording that detections are not confirmed fires.
- **No critical code risk found.** The one critical *operational* risk is credentials: an earlier ZIP contained a real `backend/.env` and that key was pasted into a chat. **Rotate it before the next live check.** This archive contains no `.env`.
- **Still open / unverifiable here:** what NASA returns for `VIIRS_SNPP_NRT` after the announced end (NOAA: 2 Nov 2026 13:00 UTC, "subject to change"), real browser behaviour, the province boundary dataset (not bundled, provenance unverified), Windows-specific setup, long-duration scheduler behaviour.

## 2. Artifact inventory and baseline

- The upload folder contained **no new ZIP** (only two earlier archives). The artifact audited is `indonesia-fire-intelligence-hardened-2026-10-27.zip` (146 entries), extracted cleanly. It was byte-identical to the previous working tree and contained no `.env`, database, `node_modules`, caches or `dist`.
- The previous report's numbers were **reproduced independently from that ZIP**: backend `pytest -q` **363 passed, 6 skipped**; frontend `tsc --noEmit` clean, `vitest` **107 passed**; production build succeeded with the >500 kB chunk warning (999 kB, 278 kB gzip). The 6 skips are all "real boundary file not fetched".
- The project has **no linter configuration**; `ruff` was run ad hoc (see section 4).

## 3. Findings

| # | Finding | Evidence | Status after v3 |
|---|---|---|---|
| D1 | `required = [...] or list(settings.sources)`: when every product is retired, a header-only or ten-day-old response was recorded as a clean `ok` run (reproduced); an empty body made the run `failed` although retired failures must not degrade | script reproduction, then `test_retirement_semantics.py::test_5_*`, `test_6_*` (fail on the old logic: mutation M01/M03) | **Fixed.** No active product -> run is never `ok` (`partial` if a retired product answered, `failed` otherwise) with the error `no active product: ...`; stored data kept; `POST /api/ingest` returns `active_sources` / `retired_sources`; `/api/health` gains `data_status.source_basis` (`active_ok`, `active_partial`, `active_failed`, `not_attempted`, `all_retired`, `no_sources_configured`) |
| D2 | `/api/health` read "now" twice and the clock was not injectable (time-dependent tests were impossible without waiting) | code review | **Fixed.** `app/clock.py`; one reading per response; `create_app(..., clock=)`, `run_ingest(..., clock=)` |
| D3 | Parser required the first line to *start with* `latitude`: a reordered, complete header was refused as "not FIRMS CSV", which would fail a whole ingest on a harmless upstream change | `test_reordered_columns_*` (red first, then fixed) | **Fixed.** The first line is read as a CSV header that must name a `latitude` column; sentences that merely start with the word are still refused |
| D4 | Duplicate column names: `DictReader` silently keeps the last | `test_malformed_bodies_*` | **Fixed** (refused) |
| D5 | `FIRMS_BASE_URL` accepted `https://user:pass@host`, a query string or a fragment (the key is appended to its path) | `test_unsafe_firms_base_urls_are_refused` | **Fixed** |
| D6 | State machine, precedence, thresholds, lifecycle and `source_basis` were not documented; README listed states without `delayed` | `test_the_readme_documents_every_state_*` (red first) | **Fixed**, plus contract tests: backend vocabulary == frontend types == status labels == README |
| V1 | One `/api/health` response mixing two database states | `test_health_snapshot.py` (fixed in the previous round) | **Already fixed**, re-verified, plus time-field separation test |
| V2 | `409 busy` consuming the rate-limit slot | `test_ingest_rate_limit_busy.py` (previous round) | **Already fixed**, re-verified incl. 8-thread concurrency |
| V3 | Unverified: NASA behaviour for a retired product | none possible here | **Deferred pending live evidence** |

Verified correct and now covered by tests: `Retry-After` honoured up to 120 s and refused beyond it; at most `FIRMS_MAX_RETRIES` retries; auth failures never retried; redirects never followed; the key never appears in API payloads (every parameterless GET route in the OpenAPI table), logs or exceptions (chain/cause/context) even if the server echoes the URL; repeated identical fetches insert 0 rows; late-arriving older rows are stored and the newest stays the newest; `source` (requested product) and `satellite` (reported) are stored as delivered; partial row rejection keeps good rows and stays visible; all-rows-rejected counts the product as failed; proxy headers never trusted (local mode refuses them, remote mode ignores them and the token is the only gate); remote ingest cannot be enabled without a token.

### Observed, not fixed (judgement calls, all low)
- If the server's clock is more than a day **behind** real time, every row is rejected as "acquisition in the future" and the run says "probable format change". Rejection examples are in the error list, but the headline is misleading.
- A response body is read fully into memory with no size cap (operator-controlled base URL; low risk).
- `last_successful_ingest_at` counts a `partial` run as a success (documented behaviour: some products did arrive).
- Province attribution, snapping and coverage were audited and **needed no change**: coverage (attributed / unmatched / pending / total) is reported, unattributed points are never labelled, snapping is opt-in and bounded, missing file means "unavailable", and tests already cover duplicate names, missing names, non-polygons, wrong CRS, out-of-range degrees, malformed JSON, missing file and points outside every polygon.

## 4. Test matrix

| Category | Command executed (cwd) | Result | Environment | Status |
|---|---|---|---|---|
| Backend baseline (ZIP as received) | `python -m pytest -q` (backend) | 363 passed, 6 skipped | Python 3.12.3, fastapi 0.162.0, starlette 1.10.0 | VERIFIED SYNTHETIC |
| Backend final | same | **473 passed, 6 skipped** (+110: `test_retirement_semantics` 34, `test_health_state_machine` 20, `test_firms_data_quality` 37, `test_security_hardening_v3` 19) | same | VERIFIED SYNTHETIC |
| Backend final, older stack | same | 473 passed, 6 skipped | fastapi 0.115.0, starlette 0.38.6, httpx 0.27.2 | VERIFIED SYNTHETIC |
| Skipped tests | `pytest -rs` | all 6 = "real boundary file not fetched" | n/a | NOT RUN (needs the boundary file) |
| Frontend types | `npx tsc --noEmit` (frontend) | clean | node/npm in sandbox | VERIFIED SYNTHETIC |
| Frontend tests | `npx vitest run` | baseline 107; **final 111 passed** (+4: basis notes, WIB/UTC labelling) | jsdom, mocked MapLibre | VERIFIED SYNTHETIC |
| Frontend build | `npm run build` | succeeded; one JS chunk 999 kB (unchanged; maplibre-gl is 784 kB of it); **no source maps**; no key-like string, no `map_key=` in `dist` | sandbox | VERIFIED SYNTHETIC |
| Smoke, real uvicorn + fake FIRMS | `python -m scripts.e2e_smoke` x2, `--reload` x2 (backend) | **22/22 each** (was 19; +3: retired product labelled and still ingested, `source_basis` partial, basis `active_ok` after recovery) | uvicorn process, local fake server | VERIFIED SYNTHETIC |
| Mutation testing | scripted breakage of the code, tests re-run | 22 effective mutants, **all caught**. Two initially survived: one was an equivalent mutant (my mutation did not change behaviour; replaced by a real one) and one needed a client-level scrub test (the layer was masked by a second scrub in `run_ingest`; test added) | sandbox | VERIFIED SYNTHETIC |
| Lint | `ruff check backend --select E4,E7,E9,F` (ad hoc, no project config) | `backend/app`: clean after removing 2 unused imports. Remaining 62 findings are in tests/scripts and are style only (22 semicolons, 6 lambda assignments, 4 one-line `if`, 3 f-strings, 2 unused variables in an old test, ...); no undefined names, no syntax errors | ruff | informational |
| Clean extraction of the final archive | extracted to an empty folder; backend `pytest` (both stacks), `npm ci`, `tsc`, `vitest`, `npm run build`, and `e2e_smoke` run from the extracted copy | backend 473 passed + 6 skipped on both stacks; frontend 111 passed; smoke 22/22; no forbidden artifact, no key value in the archive | sandbox | VERIFIED SYNTHETIC |
| Database migrations | existing migration tests (in the 473) | no schema change in v3, no new migration | sqlite | VERIFIED SYNTHETIC |
| Performance | none run | **no performance change is claimed**; no query shape changed in v3; existing regression tests pass | n/a | NOT RUN |
| **NASA live** | none | cannot reach NASA from the sandbox | n/a | **NOT RUN** |
| **Browser / WebGL / basemap / layout** | none | no browser in the sandbox | n/a | **NOT RUN** |

## 5. Change inventory

| File | Change | Why | Regression risk | Covered by |
|---|---|---|---|---|
| `backend/app/clock.py` (new) | injectable `Clock`, `utcnow()` | deterministic time tests | none | all clock tests |
| `backend/app/status.py` | `STATES`, `LIFECYCLES`, `SOURCE_BASES`, `source_basis()`, state-machine docstring | D1, D6 | low (additive) | `test_health_state_machine`, `test_retirement_semantics` |
| `backend/app/ingest.py` | `clock` param; run status judged on active products; all-retired => never `ok`, error note; result lists `active_sources` / `retired_sources` | D1 | medium (run status) | 34 tests + mutations M01-M04 |
| `backend/app/main.py` | `create_app(clock=)`; one `now` per health response; `data_status.source_basis`; clock to ingest | D1, D2 | medium | health state machine + smoke |
| `backend/app/scheduler.py` | passes the clock | D2 | low | existing scheduler tests |
| `backend/app/config.py` | stricter `FIRMS_BASE_URL` (no credentials/query/fragment) | D5 | low (may refuse an exotic URL) | `test_security_hardening_v3` |
| `backend/app/firms_client.py` | header detection by parsed header (order-independent); duplicate column names refused | D3, D4 | medium (parser) | `test_firms_data_quality` (+ all old parser tests) |
| `backend/app/boundaries.py` | removed an unused `import math` | lint | none | full suite |
| `backend/scripts/e2e_smoke.py` | SNPP declared retired in the smoke env; 3 new checks | real-process proof of lifecycle/basis | low | the script itself |
| `frontend/src/api/health.ts`, `statusLabels.ts`, `components/SourceStatusTable.tsx`, `components/AppShell.tsx` | `SourceBasis` type, `BASIS_NOTE`, note above *Status per product* | show why the result is/ isn't trustworthy | low (optional field) | 4 new frontend tests |
| `frontend/src/test/lifecycle.test.tsx` | tests appended (none removed) | frontend coverage | none | n/a |
| `README.md`, `.env.example` (unchanged this round), `docs/` | state machine, basis, lifecycle, parser/retry rules, base-URL rule, dev-only settings table, key-compromise note, verification rows | D6 | none | README contract test |

**Existing tests were not modified, removed, skipped or loosened.** No migration was added. No stored data is deleted by any change.

## 6. Security status

- **Credentials in the archive:** none (`.env`, databases, `.venv`, `node_modules`, caches, `dist` are absent; scanned for the previously exposed key value and for 32-hex strings). `.env.example` holds placeholders only.
- **Exposed key:** an earlier ZIP carried a real `backend/.env` and the value was pasted into a chat. **Treat as compromised and rotate before the next live check.** The replacement must never be sent to the assistant.
- **Key confinement:** server-side only. Not in the built frontend (only the *name* `FIRMS_MAP_KEY` appears in a UI help string), not in source maps (none are generated), not in any GET route payload, logs or exception chains (tested).
- **`POST /api/ingest`:** optional constant-time bearer token; local-only guard (loopback peer, no proxy headers, loopback `Host`); foreign `Origin` refused; `INGEST_ALLOW_REMOTE` refused without a token; rate window reserved under a lock and returned on `409`; CORS is not treated as authentication.
- **Proxy headers:** never trusted; there is no trusted-proxy setting. Optional extra: `uvicorn --no-proxy-headers`.
- **Development-only defaults:** `CORS_ORIGINS` (both loopback spellings of the Vite dev server), the loopback client/Host guard (not configurable by design), empty `INGEST_TOKEN` (= local-only, unauthenticated).

## 7. Unverified-items register

| Item | State | What would settle it |
|---|---|---|
| NASA live (key accepted, CSV columns, `satellite` codes, confidence classes, per-product volumes) | **NOT RUN** | `python -m scripts.verify_live` on the laptop (prints no secret) |
| Post-retirement behaviour of `VIIRS_SNPP_NRT` | **NOT VERIFIED**; the app assumes nothing | `verify_live --source VIIRS_SNPP_NRT` and the SNPP row of *Status per product* after 2 Nov 2026 13:00 UTC |
| Retirement date | NOAA notice (Update #2, 19 Oct 2026) says 2 Nov 2026 13:00 UTC; NASA calls it subject to change; **operator-declared in `.env`**, not hard-coded | re-check the NOAA/NASA notices; edit `SOURCE_RETIREMENTS` |
| Browser, WebGL map, basemap, theme, responsive layout | **NOT RUN** | manual plan in `docs/WINDOWS_HANDOFF.md` section 7 |
| Province boundary provenance, licence, coverage | **dataset not bundled and not obtainable here**; feature degrades to "unavailable" | follow `backend/data/boundaries/README.md`; the 6 skipped tests then run |
| Windows-specific setup | **NOT RUN** (sandbox is Linux) | `docs/WINDOWS_HANDOFF.md` |
| Long-duration scheduler / ingest behaviour | **NOT RUN** (longest real-process run is minutes) | leave the scheduler on for days, then `scripts.analyze_freshness` |
| `DELAYED_AFTER_MINUTES=180`, `STALE_AFTER_MINUTES=360` | configurable heuristics, **not validated** | `scripts.analyze_freshness` on your own data |
| Performance on real data / your machine | **NOT RUN**; nothing claimed | `scripts.benchmark_db`, real data |

## 8. Deferred on purpose
Visual redesign, bundle splitting (maplibre-gl is 784 kB of 999 kB, the map is on the first screen, the app is served from localhost), clustering, seasonal analysis, any framework or database change, removing SNPP from `FIRMS_SOURCES`.
