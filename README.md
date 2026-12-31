# FireWorks
### Indonesia Fire Intelligence
**See the Heat. Understand the Risk.**

Satellite active-fire monitoring for Indonesia from NASA FIRMS VIIRS (375 m) detections.
Detections are **not** confirmed fires, and detection counts are **not** fire-event counts.

## Portfolio overview

FireWorks is a local web dashboard that turns NASA FIRMS VIIRS active-fire detections into a map-first view of Indonesia: where detections are, which provinces have the most, and how old the data is.

![Dashboard](docs/screenshots/dashboard.png)

**What it shows**
- Indonesia or all-area scope, applied consistently to the map, figures, table, CSV export, trends and rankings.
- Province ranking from point-in-polygon attribution with a 3 km coastal snap tolerance, with hidden outside-polygon detections reported separately.
- Data freshness per satellite product, so stale data is visible.
- Light and dark themes.

**A finding from the data.** In one stored sample of 1,729 NOAA-20 and NOAA-21 detections, no cross-sensor pair matched exactly in time and position. 204 pairs fell within 375 m and 60 minutes. These are treated as separate satellite observations, not duplicates, so nothing is removed.

**Stack.** FastAPI, SQLite, React, TypeScript, Vite, MapLibre GL.

**How it was built.** I used AI coding assistants. I set the requirements, chose the design direction, ran the verification on my own machine and reviewed the results.

**Limits.** Detections are not confirmed fires. Province polygons are approximate, not official boundaries, and the boundary file is not included because permission for the underlying geometry is not verified. Without a boundary file the dashboard shows all areas. Keyboard, screen-reader and 200% zoom behaviour have not been fully tested.

## Status and what is verified

Evidence levels used below: **tested** = automated tests with synthetic fixtures / local fake servers / mocked MapLibre (jsdom);
**user-reported** = reported by the maintainer from their own machine, not independently verified by the assistant;
**not verified** = no evidence either way.

| Area | State | Evidence |
|---|---|---|
| FIRMS ingest pipeline (client, validation, dedup, retry/backoff, 429 `Retry-After`, partial failure) | implemented | tested (fake FIRMS responses) |
| Manual ingest against the **real** NASA FIRMS API | worked on the maintainer's machine (29,977 stored observations, last attempt OK, no rejected rows shown) | **user-reported**; the build sandbox cannot reach NASA; the `verify_live` output has not been recorded |
| Per-product status (`/api/health` -> `sources`), `Delayed` state, last-check time, next-tick countdown | implemented | tested; the failing/recovering product and the overall `Partial source failure` state are also exercised end to end by `scripts.e2e_smoke` (synthetic FIRMS) |
| Near-real-time dashboard: 15 s health polling (no stacked requests, stale responses ignored, paused in hidden tabs, cleaned up on unmount), local ticking ages/clock, heavy data refetched only when stored data changed | implemented | tested with fake timers in jsdom; **not verified in a browser** |
| Protection of `POST /api/ingest` (optional bearer token, constant-time compare, optional remote flag, min interval, no secret in logs) | implemented | tested (unit + real server process via `e2e_smoke`) |
| Query performance on large databases (indexes, single-scan KPIs, single-pass percentiles) | implemented | measured on a **synthetic** 400,000-row database in the build sandbox (see "Performance"); **not measured on your machine or on real data** |
| Scheduled auto-ingest (`SCHEDULER_ENABLED=true`) | implemented, opt-in, off by default | unit/integration-tested (`tick()`, thread loop, app lifespan) and, from this version, verified in a real uvicorn process (with and without `--reload`: exactly one scheduled ingest) by the shipped `python -m scripts.e2e_smoke` against a **synthetic local** FIRMS; **not verified against live NASA FIRMS** |
| Data status (`fresh/delayed/stale/ingest_failed/never_ingested/degraded/no_data`) | implemented | tested |
| Ingestion quality gate (`MAX_REJECT_RATIO`, default 0.10): a product answer with too many rejected rows is recorded `partial`, not `ok` (v3.1) | implemented | tested with fake FIRMS (`test_ingest_quality_gate.py`); the rejection rate real NASA data produces is **NOT verified** |
| Product lifecycle (`SOURCE_RETIREMENTS`, `sources[*].lifecycle`, `data_status.source_basis`, the **all-products-retired** case, injected clock) | implemented (v3) | tested with an injected clock and fake FIRMS (`test_retirement_semantics.py`, `test_health_state_machine.py`) and in a real uvicorn process (`e2e_smoke`); **what NASA returns for a retired product is NOT verified** |
| One `/api/health` response = one database snapshot and one reading of "now" | implemented (v3) | tested by committing a write from a second connection in the middle of a request |
| FIRMS CSV strictness (header order irrelevant, duplicate/missing columns and non-CSV bodies refused, header-only = valid zero rows, redirects not followed, bounded retries) | implemented (v3) | tested with fake transports; **live column/satellite codes not verified** (`verify_live` prints them) |
| Dashboard KPIs, Fire Map, Analytics, Data & Export (table, streaming CSV export), Settings, About | implemented | tested; **not verified in a browser** (layout, theme, responsive CSS, WebGL map, CARTO basemap) |
| Province attribution, province KPI, province filter on every endpoint, province ranking, outline layer, `province` CSV column | implemented, **require a boundary file you fetch yourself** (none is bundled) | tested with synthetic boundaries (always) and with the real file (tests run only when the file is present); **not verified on real fire detections** |
| Boundary file quality | file has about 2,700 vertices | measured: 38/41 control points correct, 0 wrong, 3 coastal misses of 0.1-2.4 km, open sea unmatched |
| Province backfill speed on a large database | implemented (batched, at startup) | **not measured** on a large database |
| Clustering toggle, previous-period KPI comparison, seasonal / year-over-year, historical backfill, real authentication for `/api/ingest` | **not implemented** | - |

Without a boundary file the province KPI/ranking/filter/outlines say "unavailable" and give the reason; nothing is guessed.

## Layout
```
backend/   FastAPI + SQLite (migrations/ = plain SQL, portable to PostgreSQL/PostGIS; scripts/verify_live.py)
frontend/  React + TypeScript + Vite (tokens: src/styles/tokens.css, theme: src/theme/)
```

## Setup on Windows (PowerShell) - Python 3.10+, Node 24.15+

**Backend** (first terminal):
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements-dev.txt -c constraints.txt   # pinned versions (see "Dependencies" below)
if (-not (Test-Path .env)) { Copy-Item ..\.env.example .env }   # never overwrites an existing .env; then edit backend\.env: set FIRMS_MAP_KEY (never commit or paste it anywhere)
python -m scripts.check_config            # which key source is in effect (never prints the key)
python -m pytest                          # skipped tests = boundary file not fetched yet (expected)
uvicorn app.main:get_app --factory --reload --host 127.0.0.1 --port 8000
```
**Frontend** (second terminal):
```powershell
cd frontend
npm install
npm test
npm run dev                               # open http://localhost:5173 or http://127.0.0.1:5173 (proxies /api to 127.0.0.1:8000)
```
(macOS/Linux: replace the venv activation with `source .venv/bin/activate` and `Copy-Item` with `cp`.)
Restart the backend after every edit of `backend\.env`.

### Configuration precedence (why an edited `.env` can seem ignored)
`load_dotenv()` never overrides a variable that already exists in the process environment, so **a `FIRMS_MAP_KEY` (or `INGEST_TOKEN`) set in your PowerShell session beats `backend\.env`**, even if it is an old key or an empty string. This is deliberate and standard; the app does not change it. Diagnose without printing anything secret:
```powershell
python -m scripts.check_config            # shows, per variable: set in process? set in .env? which one is in effect? do they differ?
Test-Path Env:FIRMS_MAP_KEY               # True/False only, never the value
Remove-Item Env:FIRMS_MAP_KEY -ErrorAction SilentlyContinue   # removes it from THIS PowerShell session only; .env and permanent Windows settings are untouched
```
Then restart the backend. If the variable is also defined permanently (Windows *Environment Variables* dialog) it will come back in new sessions: remove it there if you want `.env` to be the single source. Do not paste a key into a chat, issue or screenshot to debug this: `check_config` exists so you never have to.

### Checking live data (needs your key and internet)
```powershell
cd backend; .\.venv\Scripts\Activate.ps1
python -m scripts.verify_live                         # real request per product; read-only; never prints the key
$token = ""                                           # only if you set INGEST_TOKEN
$h = if ($token) { @{ Authorization = "Bearer $token" } } else { @{} }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ingest -Headers $h     # one manual ingest
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 6          # look at: sources, data_status, observations
```
Read the result like this: `sources[*].state` is each FIRMS product on its own; `observations.latest_acquisition_utc` is when the **satellite** observed (not when we fetched); `firms.last_attempt_at` is the last ingest **check**, which is an attempt and not proof that new data arrived.

### Checking the scheduler
Set `SCHEDULER_ENABLED=true` (and optionally `INGEST_INTERVAL_MINUTES`) in `backend\.env`, restart, wait about 10 seconds, then:
```powershell
(Invoke-RestMethod http://127.0.0.1:8000/api/health).scheduler        # enabled, running, ticks, last_result, next_tick_at
```
`ticks` must grow by one every interval and `last_result` should be `ok` (or `partial`, with the failing product visible in `sources`). The dashboard shows the same, with a countdown. To test the running process itself without touching NASA: `python -m scripts.e2e_smoke --reload` (starts a real uvicorn and a **synthetic** local FIRMS, runs a fixed list of checks and prints how many passed; writes nothing to your database).

### Checking the province boundaries
```powershell
python -m scripts.fetch_boundaries --accept-terms     # read the provenance warning first
python -m scripts.validate_boundaries                 # RESULT: PASS / FAIL, exit code 0 / 1 / 2
```

## Verify the live integration (do this first on your machine)
The build sandbox has no route to NASA, so the automated tests never contact it. The maintainer reports a successful manual ingest on their own machine (see the status table), but the output of `verify_live` below has not been recorded yet; run it to confirm every source and to see rejected-row details.
```bash
cd backend && source .venv/bin/activate
python -m scripts.verify_live                 # 1-day request per source; read-only; never prints the key
```
Expected: `[OK] <source>: rows=N rejected=0 ...` for each source and `LIVE CHECK PASSED`. Then:
```bash
curl -X POST http://127.0.0.1:8000/api/ingest
curl http://127.0.0.1:8000/api/health
curl "http://127.0.0.1:8000/api/observations?limit=5"
```
If `rejected` is high or a source reports "every row rejected ... probable format change", send the
`columns:` line and the rejected examples printed by the script; the validators are deliberately strict.
Checked against the official docs text (https://firms.modaps.eosdis.nasa.gov/api/area/): URL structure,
source identifiers, bbox order `west,south,east,north`, day range 1..5, and the 5000 requests / 10 min limit.
NOT confirmed against a live response: exact CSV columns, `acq_time` formatting, and VIIRS `confidence`
being exactly `l`/`n`/`h` (implemented from the VIIRS attribute table; `verify_live` will reveal any mismatch).

### Product lifecycle (Suomi NPP ends)
**Official date (checked 31 Oct 2026):** NOAA's notice *Update #3 - Final Reminder* (NESDIS / OSPO, issued 30 Oct 2026 14:00 UTC) states that delivery of all S-NPP data, VIIRS included, ceases on **2 Nov 2026 at 15:40 UTC** (22:40 WIB). It supersedes *Update #2* (19 Oct, 13:00 UTC) and *Update #1* (30-day notice; the date moved from 1 to 2 Nov because 1 Nov is a Sunday). Source: <https://www.nesdis.noaa.gov/news/update-3-cessation-of-suomi-national-polar-orbiting-partnership-s-npp-data-users-november-02-2026-1540-utc-and-decommissioning-issued-october-30-2026-1400-utc>. Other pages still show older times (a NASA Earthdata banner said 1 Nov; a 26 Oct ESA/Copernicus notice repeats 13:00 UTC): **the time changed once already, so the setting is operator-declared, not hard-coded, and must be re-checked before you rely on it.** Note this is NOAA's *delivery* cutoff: when NASA FIRMS stops serving `VIIRS_SNPP_NRT` is not verified.

**What is NOT known:** what the FIRMS API actually returns for `VIIRS_SNPP_NRT` afterwards (header-only CSV, empty body, a text message, an HTTP error, or still data for a while). The app therefore assumes nothing and does not remove SNPP from `FIRMS_SOURCES`.

**What the app does:** `SOURCE_RETIREMENTS` (in `.env.example`) lets *you* declare when a product ends. Declared products get a lifecycle in `/api/health` -> `sources[*]`: `active` (nothing declared), `retiring` (declared, still in the future), `retired` (the moment has passed). A retired product is **still fetched** and any rows it returns are stored; but its failed or empty fetches no longer make the run `partial` / the overall state `degraded`, its own state follows only the age of its newest stored observation, and its error stays visible in the table, tagged `(retired)`. Stored SNPP history is never deleted.

| FIRMS answer for a product | Counted as | Product state / run |
|---|---|---|
| valid CSV with rows | success | fresh -> delayed -> stale as the newest observation ages |
| valid header, no rows | success, 0 rows | state follows the age of stored data (a quiet product ages into delayed/stale; it is **not** a failure) |
| empty body / whitespace / plain-text message / invalid-key text | **failure** (not valid CSV) | `ingest_failed`; run `partial` -> overall `degraded` (unless declared retired) |
| HTTP 4xx/5xx, rate limit (after retries), timeout | **failure** | same as above |
| valid CSV where **every** row is rejected | **failure** (whatever `MAX_REJECT_RATIO` is) | `ingest_failed` |
| valid CSV where more than `MAX_REJECT_RATIO` of the rows are rejected (but not all) | **partial** (the valid rows are stored) | product `partial` -> state `degraded`; run `partial`; the error line gives the counts |

**If every configured product is declared retired** (`all_retired`): nothing is relied upon, so a run can never be `ok`; it is `partial` when a retired product still returned something and `failed` when none did, and its errors include `no active product: every configured product is declared retired`. Whatever those retired products still deliver is stored, nothing already stored is deleted, and their individual failures stay in their own rows. `POST /api/ingest` also returns `active_sources` and `retired_sources`. (Before v3 this case judged the retired products as if they were required, so an empty or ten-day-old response was recorded as a clean `ok` run.)

The empty-body row is a deliberate, conservative choice: an empty body cannot be told apart from a broken request, so it is reported rather than silently accepted. After 2 Nov, look at the SNPP row of the *Status per product* table (or `python -m scripts.verify_live --source VIIRS_SNPP_NRT`) to learn what NASA really returns, and keep the `SOURCE_RETIREMENTS` line in your `.env` (copy it from `.env.example`; an existing `.env` is never changed for you).

### Ingestion quality gate (`MAX_REJECT_RATIO`)
Rows are rejected one by one by the validation rules below. v3 stored the valid rows and still called the run `ok` however many rows were refused (1 valid row + 9 rejected rows was a green run). From v3.1:

- **Ratio** = `rejected / (accepted + rejected)` for one product's answer. No rows at all (a valid, empty answer) is ratio 0: it is `ok`, never `partial`, and never a parser failure.
- **Threshold** `MAX_REJECT_RATIO`, default **0.10**, accepted range 0..1 (anything else, including `nan`/`inf`, stops startup). The comparison is **strict**: a ratio exactly equal to the threshold is still `ok` (18 accepted + 2 rejected = 10% -> `ok`; 17 + 3 = 15% -> `partial`). `0` = any rejected row degrades the product; `1` = the ratio never degrades by itself.
- **Every row rejected** is a **failure** whatever the threshold (unchanged). A malformed answer (no valid header, plain text, HTML) is a failure (unchanged).
- **Effect:** the product's row in `ingestion_source_runs` is `partial` (before: only `ok` or `failed`); the run is `ok` only if every *active* product is `ok`, `partial` if at least one product answered but not all cleanly, `failed` if none answered (the existing rule, with 'answered' now including `partial`). A degraded product still counts as having answered, so it shows as `degraded` (not `never_ingested`) and `last_success_at` counts it. A degraded **retired** product does not change the run; its own row says so.
- **What it does not mean:** the valid rows of a `partial` answer are stored (each passed validation on its own) but the answer as a whole is **not** vouched for. The error line carries the counts (`9 of 10 rows rejected (90.0%) ...`), never a secret or the raw rows. `POST /api/ingest` additionally returns `degraded_sources` and `max_reject_ratio`.
- The default 0.10 is a conservative starting point, **not** calibrated against real NASA responses. Run it against your live data (`python -m scripts.verify_live`, then look at `last_rows.rejected` per product) before relying on or changing it.

## Validation rules (`backend/app/firms_client.py`)
- **What counts as CSV (v3):** the first line, read as a CSV header, must name a `latitude` column; column *order* is irrelevant (a reordered but complete header is accepted, unknown extra columns are ignored); a header with a duplicated column name is refused; a missing required column is refused; a sentence that merely starts with the word "latitude" is not a header. A valid header with no rows is a **valid answer with zero observations**; an empty body, whitespace, an HTML/JSON/plain-text message or an unrecognisable header is an **error**, never silently zero observations.
- Observations keep `source` (the product requested) and `satellite` (what the row says) as delivered; a mismatch is stored, not rewritten, and not enforced because the live satellite codes are still unverified (compare them with `scripts.verify_live`).
- Retries: at most `FIRMS_MAX_RETRIES` (0..8) after the first try; exponential back-off capped at 30 s; a `Retry-After` up to 120 s is honoured, a longer one is reported immediately instead of blocking a worker; auth failures are never retried; redirects are never followed (so the key cannot be sent to another host).
Rows are rejected (counted, never repaired) when: any numeric field is NaN/Inf/non-decimal; lat/lon out of
range; FRP negative; `acq_date` not `YYYY-MM-DD` or not a real date; `acq_time` not 1-4 digits or hh>23/mm>59;
timestamp before 2012 or more than 1 day in the future; `confidence` not in `l/n/h` (blank = missing, allowed);
`daynight` not D/N; satellite empty/odd characters; short or over-long rows. Optional fields (confidence, FRP,
instrument, brightness, daynight) may be blank. If **all** rows of a source are rejected, that source counts as failed; if more than `MAX_REJECT_RATIO` (default 10%) of them are, the source is `partial` (see the quality gate above).

## API
| Route | Notes |
|---|---|
| `GET /api/health` | backend/DB status, key configured?, ingest running?, last attempt, last successful ingest, newest acquisition + age, freshness |
| `GET /api/observations` | sort keys `time,frp,lat,lon,satellite,confidence`; `province` (exact name), `start`,`end` (ISO 8601; offsets normalized to UTC; naive = UTC; `start` inclusive, `end` exclusive; start<end required; invalid -> 422), `satellite`, `confidence` (l/n/h), `sort`, `order`, `limit<=1000`, `offset` |
| `GET /api/summary` | KPI aggregates (detections, high-confidence, FRP sum, FRP-missing count) for the filtered window; `provinces_attributed` is `null` until boundary data exists |
| `GET /api/points` | GeoJSON hotspots (`[lon,lat]`), `limit` default 20000; if more match, highest-FRP are returned and `meta.truncated=true` |
| `GET /api/facets` | distinct satellite codes and provinces stored |
| `GET /api/observations/export.csv` | Same filters/sort as the table, streamed (UTF-8 BOM, CRLF, Excel-friendly). `metadata=true` prepends `#` lines. 413 above `EXPORT_MAX_ROWS` |
| `GET /api/analytics/timeseries` | `bucket=day\|week\|month`, `tz=wib\|utc` (default wib). Buckets with no stored data are omitted (not zero) and listed in `missing_buckets`; first/last bucket flagged `partial` |
| `GET /api/analytics/breakdown` | by confidence (blank = `unknown`), by satellite, FRP mean/median/p95/max (FRP-less detections excluded), peak day, days with data |
| `GET /api/regions/grid` | `cell=0.25\|0.5\|1`, `rank_by=detections\|frp`, `limit`. **Grid cells, not provinces** |
| `GET /api/regions/provinces` | ranking by detections or FRP from stored point-in-polygon attribution + `coverage` (attributed / unmatched / pending). Unmatched detections are reported, never forced into a province |
| `GET /api/boundaries/provinces` | the loaded boundary file, byte-for-byte (404 when none) |
| `POST /api/ingest` | manual ingest; local-development only (see Security); 409 busy, 503 key missing / DB busy |

When calling with a `+HH:MM` offset from curl, URL-encode the plus (`%2B07:00`); an unencoded `+ HH:MM` pattern is tolerated.

## Map and filters (Phase 4)
- `observations`, `summary` and `points` share one filter definition (`backend/app/filters.py`) and the frontend sends one query string to all of
  them, so KPIs, map points and tables cannot disagree (covered by tests). The time window is relative to the last "Refresh" click.
- "Refresh" reloads from the local database only; it never contacts NASA. Ingest is still `curl -X POST http://127.0.0.1:8000/api/ingest`.
- Basemaps are CARTO `dark-matter` / `positron` GL styles loaded by **your browser** from basemaps.cartocdn.com (needs internet; check CARTO's
  terms/attribution for your use). Theme switch swaps the basemap and re-adds the hotspot layers; if the basemap cannot load, hotspots are drawn on a blank background and a notice is shown.
- Colors: FRP < 10 / 10-50 / 50-100 / >= 100 MW (same in both themes); grey = detection without an FRP value.
- Implemented since: province filter, province outline layer (needs a boundary file). Still not implemented: clustering toggle, previous-period comparison.
- The map itself (WebGL rendering) is NOT covered by automated tests, only the layer/theme/data logic against a mocked MapLibre. Check it visually.

## Province boundaries (read this first)
**No boundary file ships with this project.** Until you add one, province KPI/ranking/filter show "unavailable" with the reason, and nothing is guessed.
```
cd backend && python -m scripts.fetch_boundaries --accept-terms     # then restart the backend
python -m scripts.validate_boundaries                               # PASS/FAIL against explicit criteria (exit code 0 / 1 / 2)
```
- Why not bundled: the evaluated 38-province file is labelled CC BY 4.0 by its repository, but that repository's own license note says the geometry may derive from third-party sources and points to a `SOURCE.md` that returns 404, so upstream terms are unknown. You accept that explicitly with `--accept-terms` (details: `backend/data/boundaries/README.md`). For published or commercial work use an official, documented source and qualify it with `validate_boundaries`.
- Measured quality (41 control points: 38 correct, 3 coastal cities 0.1-2.4 km outside the simplified polygons = unmatched, **0 wrong**; open sea 45+ km from land = unmatched). The file has about 2,700 vertices: approximate to a few km.
- Method: a detection belongs to a province only if its point lies inside (or on the edge of) that polygon; shared-edge points resolve deterministically to the first polygon. Optional `PROVINCE_SNAP_KM` (default 0, max 25) also accepts points just outside; with 5 km all 41 control points are correct and the open sea stays unmatched. Changing the file or the snap value changes the stored boundary version and all rows are re-attributed at the next start.
- Storage: migration `002_province.sql` adds nullable `province` and `province_ver` columns (additive; existing rows untouched). New detections are attributed at ingest; existing rows are attributed at startup (batched, idempotent; ~seconds per 100k rows, longer for very large databases). `province_ver` NULL = not attributed yet; `province` NULL with a version = outside every polygon.
- **What the map receives:** `GET /api/boundaries/provinces` serves a *separate, valid* GeoJSON. The source file, its SHA-256 and provenance are kept unchanged (`X-Boundary-Source-SHA256` header). Features whose geometry is invalid in the source (the 38-province file has 2: Papua Barat, Maluku) are repaired with `shapely.make_valid`; untouched features keep their exact source geometry, every original vertex of a repaired feature is kept, and the document declares the change in an `ifi_provenance` member (CC BY asks for changes to be indicated). If nothing needs repair, the source bytes are served as they are.
- **Pass criteria of `validate_boundaries`** (`backend/app/qualification.py`; exit 0 = PASS, 1 = readable but FAILS, 2 = unreadable): feature count 38 and names equal to the 38 current provinces; **no** control point attributed to a wrong province; every non-coastal control point correct; at least 38 of 41 control points correct (`--min-correct`); the 3 known coastal points (Jayapura, Ambon, Bengkulu) may be unmatched in strict mode but must be correct once `--snap-km` is 3 or more; every open-sea point stays unattributed. A file that matches nothing never passes.
- Province attribution is derived from coordinates; it is not part of the FIRMS data. The CSV export gets a trailing `province` column (earlier columns unchanged).

## Pages
| Page | Content |
|---|---|
| Dashboard | KPIs + map + data status (as before) |
| Fire Map | full-height map, same filters/layers; **Provinces** chip draws simplified outlines (fetched once, on demand) |
| Analytics | daily/weekly/monthly trend (detections or summed FRP, 7-day average only where 7 consecutive days exist), confidence distribution, summary statistics, satellite comparison. Seasonal panel stays an explicit empty state until ~a year of history exists |
| Regional Intelligence | **Provinces** tab (point-in-polygon ranking + coverage, 'Filter' applies a province to the whole app) and **Grid cells** tab (0.25/0.5/1 deg; never claims a province) |
| Data & Export | paginated, sortable table + CSV export |
| Settings | theme + read-only server config (edit `backend/.env` to change) |
| About & Methodology | definitions, time zones, data-status meanings, limitations, attribution |
All aggregate endpoints reuse the dashboard filter definition, and tests assert that trend totals, distributions, satellite sums and grid sums equal `/api/summary` for every filter combination.

## Data & Export (page)
Table (server-side pagination 25/50/100, sortable columns, UTC and WIB columns) and CSV export share the dashboard filter state:
time range (24 h / 3 d / 7 d / 30 d / all / **custom WIB dates**, where `to` is inclusive), satellite, confidence.
- The export link carries the same query + sort but no limit/offset, so the file holds the whole filtered set. The browser downloads it directly; the frontend never holds the rows.
- The export is pinned to a `max_id` snapshot taken at request start, so the file always matches the row count in `X-Export-Row-Count` / metadata even if an ingest finishes meanwhile.
- Text fields beginning with `= + - @` are prefixed with `'` to prevent spreadsheet formula injection; numeric columns are never altered. Missing FRP/confidence stay blank (not 0).
- Filename: `fire-observations_exported-YYYYMMDD[_from-..][_to-..][_sat-..][_conf-..].csv`. Empty result = header-only file (the button is disabled with an explanation instead).

## Data status
`GET /api/health` -> `data_status.state` (single most actionable label) plus independent booleans. The legacy `observations.freshness` is unchanged.
| state | meaning |
|---|---|
| `ingest_failed` | last attempt failed (screen shows last good data) |
| `never_ingested` | no ingest has ever succeeded |
| `degraded` (shown as "Partial source failure") | last run succeeded for some sources only, or a source answered with more than `MAX_REJECT_RATIO` rejected rows; `sources` in `/api/health` shows which |
| `no_data` | ingest works, nothing stored |
| `delayed` | newest acquisition older than `DELAYED_AFTER_MINUTES` (default 180) but not yet stale. **Heuristic default**: satellites pass in bursts, so a normal gap between overpasses can look like this; tune both thresholds with `scripts.analyze_freshness` |
| `stale` | newest **acquisition** older than `STALE_AFTER_MINUTES`; ingest itself may be fine (polar-orbit overpass gaps) |
| `fresh` | newest acquisition within the threshold |
Flags: `ingest_failed`, `never_succeeded`, `observation_stale`, `ingest_overdue` (scheduler enabled and no success for > 2 intervals).

**State machine and precedence.** `state` is the FIRST rule that matches, in this order: `ingest_failed` > `never_ingested` > `degraded` > `no_data` > `stale` > `delayed` > `fresh`. So a failed last run is shown as `ingest_failed` even if the data on screen is fresh, and a partial run outranks staleness. A product declared retired skips the first three rules (only the age of its stored data decides). `delayed` and `stale` are **configurable heuristics** (`DELAYED_AFTER_MINUTES=180`, `STALE_AFTER_MINUTES=360`; scheduler interval 15 min when enabled), not scientifically validated limits; with the scheduler disabled `ingest_overdue` is always false. These rules are pinned by `tests/test_health_state_machine.py` (seeded database + injected clock, threshold edges 180/181 and 360/361 included).

**Which products the result rests on: `data_status.source_basis`.** One extra field says what the run-level result is *based on*; retired products never change it (their own row keeps their failures):

| `source_basis` | meaning |
|---|---|
| `active_ok` | every active product's last attempt succeeded |
| `active_partial` | some active products did not succeed cleanly: one failed, was never fetched, or answered over the rejected-row threshold (`partial`); at least one active product answered |
| `active_failed` | no active product answered (every active product's last attempt `failed`) |
| `not_attempted` | there are active products but none has been fetched yet |
| `all_retired` | **every configured product is declared retired**: nothing is relied upon. The run is then never `ok` (`partial` if a retired product still answered, `failed` otherwise) and says so in its errors; the dashboard shows a note above *Status per product* |
| `no_sources_configured` | nothing configured. A running server never reports it: an empty `FIRMS_SOURCES` is refused at startup |

**Product lifecycle** (`sources[*].lifecycle`, from operator configuration only): `active` (no retirement declared; not a promise that NASA still serves it), `retiring` (declared, still in the future), `retired` (the declared UTC moment has passed; exactly *at* that instant counts as retired). The same vocabulary is used by the API, the frontend types (`frontend/src/api/health.ts`) and this document; `tests/test_health_state_machine.py` fails if any of them drifts.

**Time semantics.** Everything is UTC internally and in the API (`...Z`); the UI shows WIB with the zone always labelled and UTC in tooltips. Four different times are never merged: the satellite **acquisition** time (`observations.latest_acquisition_utc`), the last **ingest** (`firms.last_successful_ingest_at` / `last_attempt_at`), the per-product **check** (`sources[*].last_attempt_at`) and the **server** time (`server_time_utc`, one reading per response, used for every age and lifecycle decision in it). A fresh `/api/health` response or a UI refresh is never evidence that the satellite data is fresh.
Header times are WIB (tooltip = UTC); the database stores UTC.

**Choosing `STALE_AFTER_MINUTES` from evidence** (default stays 360 until you have data):
`cd backend && python -m scripts.analyze_freshness` (read-only) groups acquisition times into overpass clusters, reports gaps, and says how many *normal* gaps already exceed your threshold. It only suggests a value once >= 6 gaps exist. Run it after a few days of scheduled ingestion.

## Auto-ingest scheduler (opt-in)
```
SCHEDULER_ENABLED=true           # default false
INGEST_INTERVAL_MINUTES=15       # 5..1440
SCHEDULER_INITIAL_DELAY_SECONDS=10
```
Restart the backend after editing `backend/.env`; `/api/health` -> `scheduler` shows enabled/running/ticks/last_result/last_error, and the dashboard "Data status" panel shows it.
- **Design:** one daemon thread inside the API process that calls the same `run_ingest()` as `POST /api/ingest` and `python -m scripts.ingest_once`. No second ingest implementation. Chosen over APScheduler/Celery because there is one fixed-interval job, no extra dependency, and `tick()` is directly testable.
- **Safety:** a failed or crashing cycle is contained and recorded, the next cycle still runs; overlaps are blocked by the in-process lock and the DB `running` row; a cycle is skipped if another process ingested within half an interval; dedup is the DB UNIQUE key.
- **Why opt-in:** with `uvicorn --reload` every saved file restarts the server and would call NASA.
- **Risks:** per-process (N workers = N schedulers: harmless but wasteful, use ONE worker); no catch-up after downtime; the thread dies with the process; FIRMS NRT data lags the satellite, so a successful cycle does not mean new observations (that is what `stale` shows). 15 min x 3 sources is far below the documented 5000 requests / 10 min limit.
- **Windows alternative (no always-on API needed):** Task Scheduler, action `backend\.venv\Scripts\python.exe`, arguments `-m scripts.ingest_once`, start in `backend`, repeat every 15 min. Exit codes: 0 ok, 1 partial/failed, 2 config, 3 busy.

## Dependencies (pinned since v3.1)
- `backend/requirements.txt` pins the **direct** runtime dependencies with `==`; `requirements-dev.txt` adds `pytest==9.2.0`; `backend/constraints.txt` is the full `pip freeze` (transitive packages too) of a clean virtual environment. Install with `pip install -r requirements-dev.txt -c constraints.txt` (runtime only: `-r requirements.txt -c constraints.txt`).
- **Evidence:** Python 3.12.3, Linux x86_64, fresh venv: install from the manifests, `pip check` clean, full backend suite run. A second fresh venv installed with `-c constraints.txt` reproduced an identical `pip freeze`, and the suite passed there as well. `numpy` is pinned explicitly because the code imports it directly (it also arrives through `shapely`).
- **Not verified:** other Python versions (the README asks for 3.10+; only 3.12.3 was tested), Windows (a few extras such as `colorama` are platform-specific and are not in `constraints.txt` if they were not installed on Linux), and a long-term install from PyPI (yanked or removed releases would need a deliberate re-pin).
- **Upgrading is deliberate:** change a pin in `requirements.txt`, install into a fresh venv, run `python -m pytest`, then regenerate `constraints.txt` with `pip freeze` from that venv. The frontend is pinned separately by `frontend/package-lock.json` (`npm ci`).

## Running the tests
```
cd backend && python -m pytest
cd frontend && npm test && npx tsc --noEmit && npm run build
```
- **The backend suite is hermetic** (since the hardening round): every test runs with the application pointed at an empty temporary folder, so it never reads your real `backend/.env`, never opens `backend/data/fire.db`, and ignores any `FIRMS_*` / `SCHEDULER_*` ... variable exported in your shell. `os.environ` and the logging redaction state are restored after each test, and after each test the suite checks that `backend/.env` and `backend/data/` were not touched (name, size, modification time; contents are never read). Details and the order-independence switch: `docs/TESTS.md`.
- Tests that need the real 38-province file on your machine are **opt-in** and shown as SKIPPED by default: `set FIREWORKS_TEST_REAL_BOUNDARIES=1` (PowerShell: `$env:FIREWORKS_TEST_REAL_BOUNDARIES = "1"`) after `python -m scripts.fetch_boundaries --accept-terms`. Everything else, including the synthetic-boundary tests, always runs.
- The suite is independent of HTTP test-client buffering and of `TestClient(client=...)`: CSV streaming is verified on the generator and at the ASGI layer (the exact messages the server sends). Earlier rounds ran it against FastAPI 0.115.0 / 0.120.0; since v3.1 the manifests pin one tested set (above) and the other versions are no longer re-verified.
- No automated test contacts NASA or CARTO. The frontend tests run in jsdom with a mocked MapLibre, so they do not prove that the map renders.

## Source quality tooling (read-only)
* `python -m scripts.diagnose_source_quality data\fire.db [--source ...] [--since ...] [--until ...] [--json] [--save-snapshot PATH]` describes what is **stored**: confidence distribution, acquisition-minute concentration and burst indicators, FRP and I4 statistics, null counts, duplicate indicators, day-by-day shares. It never writes to the database, never migrates or ingests, never imports the application, never reads `.env` or environment variables, and labels every result *database-derived* (it is not an API verification).
  * **SQLite WAL, in plain words:** the application keeps its database in WAL mode, so a committed transaction can sit in `fire.db-wal` and be missing from `fire.db`. **Do not copy `fire.db` by hand** (you would silently lose those rows), and do not read it in immutable mode while the application is writing. The tool therefore picks the access mode by looking at the side files (`--mode auto`, the default): no `-wal` content and no `-journal` -> `immutable` (no side effects); otherwise -> `snapshot` (SQLite's online backup API: one consistent snapshot of every committed transaction, taken while the application keeps running). `--mode immutable` **refuses** (exit 2) when WAL content exists instead of reading a stale view; `--mode readonly` reads the live file directly. The report states the mode used and whether committed WAL content is included.
  * `--save-snapshot PATH` also writes the snapshot to a single, self-contained, integrity-checked file (it will not overwrite anything and leaves no partial file on failure); study that file later with `--mode immutable`.
  * Side effects: the original's main file and `-wal` are never modified. In `snapshot`/`readonly` mode SQLite itself may create or refresh the `-shm` shared-memory file while reading, as any WAL reader does.
* `docs/NOAA20_SOURCE_QUALITY_AUDIT.md` is the evidence-labelled audit of an unusual NOAA-20 pass (25 Oct 2026): confirmed facts, source-code findings, hypotheses that are not excluded, and the evidence that would settle them. Nothing in the application was changed because of it.

## Geographic and data-quality design documents (decision stage; nothing here is implemented)
* `docs/GEOGRAPHIC_DATA_SOURCE_EVALUATION.md`: evaluation of BIG, BPS, GADM, geoBoundaries and Natural Earth as province-boundary sources (authority, structure, CRS, licence, redistribution), the measured assessment of the current boundary file and of its 38/41 control-point score, and the recommendation. Licence terms that could not be established are marked **UNKNOWN** and treated as "not redistributable": **no boundary file is bundled**.
* `docs/TERRITORIAL_CLASSIFICATION_DESIGN.md`: design of a classification that separates province polygons, Indonesian land without a polygon, foreign land, unspecified water, ambiguous shoreline and unknown, from four distinct reference layers, without inferring maritime jurisdiction from province polygons.
* `docs/OBSERVATION_QUALITY_DESIGN.md`: additive design for storing `scan` / `track` / `version` and for a separate, versioned, reviewable quality-flag layer with raw and quality-screened KPIs kept apart; worked example: the NOAA-20 anomaly of 25 Oct 2026.
* `docs/PROVINCE_CODE_MAPPING.md` (P3.2a): province name -> Kemendagri code mapping for the 38 provinces, with source, edition, reference date and verification status. **Every code is SECONDARY; none is verified against the primary decree**, and the document lists what still has to be checked. Ambiguous names return `AMBIGUOUS`, never one province.
* `docs/GEOMETRY_VALIDATION.md` (P3.2a): `python -m scripts.validate_geometry`, a read-only checker for a boundary GeoJSON (feature / vertex counts, CRS and datum assumption, invalid geometries and their kind, repair reported separately with area change, duplicates, exit codes). No dataset is bundled.
* `docs/GEOGRAPHIC_BENCHMARK.md` (P3.2a): stratified benchmark (development versus acceptance). SYNTHETIC results prove the machinery only; the real-world cases are all `ground_truth = UNKNOWN` and have **not been run**: no accuracy claim.
* `docs/TERRITORIAL_CLASSIFICATION_IMPLEMENTATION.md` (P3.2a): the pure, independent territorial classification engine (`backend/geo/`): seven classes, precedence S1-S7, four separate layer types, **no tolerance adopted**. It is not wired into ingest, the API, the database, the KPIs or the frontend: the application's behaviour is unchanged.
* `docs/REAL_WORLD_GEOGRAPHIC_BENCHMARK.md` (P3.2a.1): the real-world benchmark design: 742 frozen cases (development / acceptance, hashes recorded), truth kinds and how independent each is, the fixed experiment grid and the protocol the runner enforces. **No field-survey ground truth exists in this work; no pass is claimed; no tolerance is adopted.**
* `docs/GEOGRAPHIC_DATA_PROVENANCE.md` (P3.2a.1): Natural Earth (public domain, **OFFICIAL**; versions, tags, download date, SHA-256), the legacy province file (user's copy NOT AVAILABLE; upstream copy hash equals the pin; licence UNKNOWN), sources not available, measured source checks and conflicts. No dataset is in the release.
* `docs/GEOGRAPHIC_BENCHMARK_RESULTS.md` (P3.2a.1): MEASURED results per layer set, configuration, category, with confusion matrices, false assignments, coverage / abstention, and the sensitivity analysis. Raw reports in `docs/results/`.
* `docs/GEOGRAPHIC_BENCHMARK_LIMITATIONS.md` (P3.2a.1): what the evaluation cannot show, the data that is not available, and the eight decisions that stay open (tolerance, province by proximity, Natural Earth, the legacy file, maritime, migration readiness, ...).
* `docs/P3_2A2_DECISION_REGISTER.md` (P3.2a.2): nine geographic decisions (tolerances, province by proximity, Natural Earth, the legacy layer, maritime L3, water mask L4, migration, the derived edge points, Natural Earth byte verification), each with evidence, missing evidence, alternatives, risks, a technical recommendation and an owner-approval line. **Every status is OPEN**; only the owner changes one.
* `docs/P3_2A2_EVIDENCE_ACQUISITION_PLAN.md` (P3.2a.2): how to obtain independent, licensed, traceable ground truth (at least 50 independent acceptance points in each of coastal, small island, land border and provincial border), the point schema (`docs/templates/independent_evidence_points_template.csv`), leakage prevention, and the validator `python -m scripts.validate_evidence_points`. Planning only; nothing downloaded.
* `docs/WINDOWS_HANDOFF.md` section A (P3.2a.2): clean-install acceptance in a new folder with a temporary database (`python -m scripts.clean_install_check`). **Windows is NOT VERIFIED until the maintainer runs it.**
* `docs/P3_2A3_WINDOWS_FINDINGS.md` (P3.2a.3): the first real Windows result for P3.2a.2 (1127 passed, 13 skipped, 1 failed), the root cause of the one failure (a test-harness false positive: `socket.gethostname` read by `platform` via shapely, no network), the fix, the 13 skipped tests explained one by one, and my own corrected audit statements. Windows for P3.2a.3 itself is **NOT VERIFIED** until a new report arrives.
* `docs/P3_2A4_WINDOWS_FINDINGS.md` (P3.2a.4): the second Windows result (P3.2a.3: 1150 passed, 13 skipped, 6 failed) and its two test-harness root causes (a child process without `SYSTEMROOT` cannot create a socket object: WinError 10106; an exact-count assertion on benign hostname events), the fix (environment allowlist, provenance instead of a count, hook installed first, real loopback listeners proving no traffic), an erratum to the P3.2a.3 findings, and the 13 skipped tests split into measured and derived. Windows for P3.2a.4 itself is **NOT VERIFIED** until a new report arrives.
* `docs/NOAA20_SOURCE_QUALITY_AUDIT.md`: the evidence-labelled audit that motivates the quality design.

## Making a release (what it refuses to ship)
```
cd backend
python -m scripts.make_release --check-only    # pre-flight: runs every check, writes nothing
python -m scripts.make_release                 # writes ..\release\FireWorks-<date>.zip, only if every check passes
```
Do **not** zip the folder by hand: a hand-made ZIP once carried `backend/.env` (with the FIRMS key), `backend/data/fire.db` and a database backup. `make_release` is fail-closed:
- **Never packaged, reported as "left out":** `backend/.env`, `backend/data/*.db*`, `backend/data/backups/`, the boundary GeoJSON in `backend/data/boundaries/` (not redistributed), logs, a stray `package-lock.json` at the project root, and generated folders (`node_modules`, caches, venvs, `dist`, `release`).
- **Refuses (exit 1, no ZIP is left behind):** a sensitive-looking file anywhere else (a `.env*`, `*.db`/`*.sqlite*`, `*.bak`, `*.pem`/`*.key`, `*backup*` data file, a source map, a log), a symlink, an oversized file, or a file type that is not on the allow-list; and any content that looks like a secret: a key-shaped 32-hex string, a key/token/password assignment with a real-looking value, vendor tokens, private-key blocks, bearer tokens, or the **exact value** of `FIRMS_MAP_KEY` / `INGEST_TOKEN` taken from your `backend/.env` or your environment (so a key pasted into any file or file name is caught). `--strict` additionally fails when the local files above merely exist.
- **The finished ZIP is re-opened and audited** member by member with the same rules before it is renamed into place: no duplicate members, no names that collide when case is ignored (Windows/macOS), no backslash / drive-letter / parent-reference paths, and every file's SHA-256 must match `RELEASE_MANIFEST.txt` (nothing missing from it, nothing orphaned in it). A refusal or an I/O error leaves no `.partial` behind and never touches an older ZIP at the output path. Symbolic links and junctions (files **or directories**) and paths that differ only by case are refused, not skipped silently.
- `python -m scripts.make_release --verify X.zip` audits an existing ZIP with the same rules (it builds nothing).
- The report names the file, the line and the rule, never a secret value (values are redacted from every output line, including file names).
- `.env.example` ships only placeholders (`FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE`, empty `INGEST_TOKEN=`). If you ever paste a real key into any tracked file, rotate it: the check stops the ZIP, it does not un-leak a key that already left your machine.

## Troubleshooting
| Symptom | Likely cause / fix |
|---|---|
| `firms.key_configured: false` | key missing in `backend/.env` or backend not restarted |
| Backend exits with `ConfigError` | read the message; e.g. `FIRMS_DAY_RANGE` must be 1..5, key charset |
| Header says **Stale** but ingest OK | satellites pass in bursts; run `scripts.analyze_freshness` before changing the threshold |
| **Ingest failed** | `curl /api/health` -> `firms.last_attempt_error`; 429 = rate limit (Retry-After is honored) |
| Sidebar buttons visible on desktop | hard-refresh (Ctrl+F5); fixed by `.btn.menu-btn` specificity in `app.css` |
| Export button disabled | 0 rows, or more than `EXPORT_MAX_ROWS` (narrow the filters) |
| Scheduler shows `enabled but FIRMS_MAP_KEY missing` | set the key, restart |
| Province KPI shows '—' | boundary file missing/invalid: `curl /api/health` -> `provinces.status`; run `scripts.fetch_boundaries --accept-terms`, restart |
| Many detections 'outside polygons' | simplified coasts; check `scripts.validate_boundaries`, consider `PROVINCE_SNAP_KM=5` or a finer official file |
| Map has no background | CARTO basemap blocked/offline; hotspots still drawn |

## Performance (measured, synthetic data, build sandbox)
`python -m scripts.benchmark_db --rows 400000` builds a temporary database of random coordinates/times (never real fires) and times the endpoints in-process. Results on the SAME 400,000-row, 30-day database, previous release code versus current code, same machine and session, median of 3 runs (your hardware will differ; run it yourself):

| Endpoint | before | after | change |
|---|---|---|---|
| GET /api/health (polled every 15 s) | 50 ms | 9 ms | 5.8x faster |
| GET /api/summary, 24 h | 50 ms | 10 ms | 4.8x faster |
| GET /api/summary, 30 d | 1,379 ms | 141 ms | 9.8x faster |
| GET /api/analytics/breakdown (all) | 1,824 ms | 878 ms | 2.1x faster |
| GET /api/regions/provinces, 30 d | 996 ms | 400 ms | 2.5x faster |
| GET /api/regions/grid, 30 d | 1,803 ms | 643 ms | 2.8x faster |
| GET /api/analytics/timeseries (day, all) | 416 ms | 296 ms | 1.4x faster |
| GET /api/points, 3 d (20,000 points) | 651 ms | 686 ms | about the same |
| GET /api/observations (page 1 / offset 100000) | 7 / 10 ms | 7 / 10 ms | about the same |
| Province back-fill (UPDATE of the province columns) | about 98,000 rows/s | about 28,600 rows/s | **3.4x slower** (the covering index must be rewritten) |

**Migration `005_source_time_index.sql` (v3.1), measured:** the per-product freshness lookup in `GET /api/health` (`SELECT MAX(acq_datetime_utc) FROM observations WHERE source=?`, once per configured product) walked every index entry of that product. On the same 400,000-row synthetic database (three products, Linux sandbox) the three lookups together took a median of **34.8 ms before** and **0.010 ms after** the migration, with identical answers; the query plan changed from `sqlite_autoindex_observations_1` to `idx_obs_source_time`. Costs: the file grew from 126.3 MB to 144.5 MB (+14%) and the migration took 0.56 s. These are sandbox numbers on synthetic data; they show the index is used, not what your machine will see.

What changed and why (each step measured first): migration `004_perf_indexes.sql` adds a partial index (the health check was a 39 ms full table scan) and a covering index for time-window aggregates; KPIs and province coverage are computed in one scan instead of two; FRP percentiles and "peak day" use one pass instead of one sorted scan per value (identical results, verified on the 400k-row data). **Costs, measured:** the database file grew from 112 MB to 154 MB (+37 %) at 400,000 rows; the province back-fill is about 3.4x slower because the covering index contains the province columns (one-time work: about 1 s for 30,000 rows, about 35 s for 1,000,000); and the indexes are built once, at the first start after upgrading (0.8 s on the 400,000-row database in the sandbox). At your current size (tens of thousands of rows) every endpoint is already fast; the gains matter after roughly a month of scheduled ingestion. Not optimised: the points endpoint (JSON building), the timeseries grouping.

## Concurrency model
- One SQLite connection **per request / ingest run** (no shared global connection); WAL mode; `busy_timeout` (default 5 s);
  write transactions use `BEGIN IMMEDIATE`; multi-query reads use one snapshot (`/api/health` reads the aggregate numbers **and** every per-product row inside the same read transaction, so one response never mixes two database states; acquisition time, ingest time, server time and per-product check time remain separate fields). Lock timeouts return HTTP 503 + `Retry-After`.
- Network I/O happens outside DB transactions. Each source's rows are inserted in one atomic transaction, so a failed batch leaves the last good data untouched.
- Ingestion guards: an in-process `threading.Lock` **plus** a DB-level `running` row (TTL `INGEST_LOCK_TTL_MINUTES`, default 30).
  The DB guard also works across several backend workers on the same file, but it is TTL-based without a heartbeat: a crashed run blocks others until the TTL passes,
  and a run longer than the TTL could be overlapped. SQLite has a single writer; for multi-host deployment move to PostgreSQL and use advisory locks.

## Security
- `FIRMS_MAP_KEY` is read from `backend/.env` (git-ignored) and validated for charset. The browser only calls `/api/*`; the key is never in the bundle.
  Errors are scrubbed; httpx/httpcore request logging is forced to WARNING and a global log filter redacts the key. Regenerate any key ever pasted in chat/issues/commits.
- **`POST /api/ingest`**: without `INGEST_TOKEN` it is local-development only and **not authenticated**; with `INGEST_TOKEN` set (16+ characters) every call must send `Authorization: Bearer <token>` (constant-time comparison; 401 otherwise, failures are logged without the value). A valid token does **not** open the endpoint to remote clients by itself: that needs `INGEST_ALLOW_REMOTE=true`, which the configuration refuses without a token. Manual triggers are spaced by `INGEST_MIN_INTERVAL_SECONDS` (default 30; 429 + `Retry-After`) to protect the FIRMS quota; the scheduler and `scripts.ingest_once` are separate internal paths. The token lives only in `backend\.env`/environment variables, is redacted from logs, and must never be put in frontend code (the UI never calls this endpoint). The local-only guard below still applies when no token is set.
- **Local-only guard (no token configured):** It refuses non-loopback clients, proxied requests
  (`X-Forwarded-For`/`Forwarded`/`X-Real-IP`), unexpected `Host` headers (DNS rebinding) and foreign `Origin` headers (cross-site POST).
  These are guardrails, not authentication, and **CORS is not authentication** (it only controls which sites may read responses).
- **`FIRMS_BASE_URL`:** the key is appended to this URL's path, so it must be `https` (plain `http` only for `127.0.0.1`/`localhost` test servers) and may not contain credentials, a query string or a fragment; otherwise the app refuses to start.
- **Proxy headers are never trusted.** There is no trusted-proxy setting. In local mode (no `INGEST_ALLOW_REMOTE`) any `X-Forwarded-For`/`Forwarded`/`X-Real-IP` header makes the request fail; in remote mode (token required) those headers are ignored and the token is the only gate. Optional belt and braces: start uvicorn with `--no-proxy-headers`.
- **Which settings are development defaults:**

| Setting | Default | Meaning / when to change |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | the Vite dev server; set your real origin(s) for any other deployment |
| allowed `Host` / loopback clients | `127.0.0.1`, `localhost`, `::1` | **not configurable by design** (local-only guard); remote use needs `INGEST_ALLOW_REMOTE=true` **and** `INGEST_TOKEN` |
| `INGEST_TOKEN` | empty | empty = local-only, unauthenticated; set 16+ characters before exposing anything |
| `INGEST_ALLOW_REMOTE` | `false` | refused unless a token is set |
| `INGEST_MIN_INTERVAL_SECONDS` | `30` | spacing of manual triggers (quota protection) |

- **Credentials seen in a chat or an earlier ZIP are compromised.** An earlier archive of this project contained a real `backend/.env`, and that key was also pasted into a conversation. Treat it as exposed: request a new key at the NASA map-key page, put it only in your local `backend\.env`, and never put it in an archive, screenshot, issue or chat. This archive contains no `.env`.
- **Origins:** the browser treats `http://localhost:5173` and `http://127.0.0.1:5173` as different origins, so `CORS_ORIGINS` lists both by default; open the dashboard at either. Anything else (another port, `https`, another host, `null`) is refused for `POST /api/ingest` and receives no CORS grant. The Origin choice never relaxes the other guards: remote client, proxy headers, unexpected `Host` and the token are still enforced. (The dashboard itself never POSTs to `/api/ingest`; this matters for browser-based tools you may add.)
- **Rate limit and `409`:** the manual-ingest window is reserved under a lock (simultaneous callers cannot both pass). A request refused as *busy* (`409`, because the scheduler or another run is working) asked nothing from NASA, so it gives the window back; a run that did reach NASA, even a failing one, keeps it.
- Run the API bound to loopback (`--host 127.0.0.1`). Do not expose it with `--host 0.0.0.0`, a tunnel, or a reverse proxy until real authentication
  (e.g. a bearer token / mTLS / internal-only network) is added; behind a proxy the loopback checks would otherwise see every client as local.
- `.env`, `*.db` are git-ignored; `.env.example` has a placeholder only; test fixtures are labeled synthetic and contain no credentials.

## Other notes
- Freshness is judged from the newest stored **acquisition** time, never from "a refresh ran".
- The Vite build warns that the JS bundle is about 1 MB (gzip about 280 KB). Measured: `maplibre-gl` alone is 784 KB of it, the map is on the first screen and the app is served from localhost, so splitting would not shorten the first paint. **Deferred on purpose**; revisit only if you host it remotely.
- Dedup key: `(source, satellite, acq_datetime_utc, latitude, longitude)`.
- The scheduler is implemented (opt-in, see "Auto-ingest scheduler"). It needs a persistent process (VPS/Docker or your own machine), not serverless hosting, and is not verified against live FIRMS.
