# Windows PowerShell handoff (for when you are back at your laptop)

Nothing here was run on your laptop by the assistant, and **NOTHING below was verified on Windows**: the release was built and tested on Linux (see `docs/TESTS.md`). Everything here is for **you**, later; you are not asked to run anything now. Do not paste any key, token or `.env` content anywhere.

The folder inside every release ZIP is called **`FireWorks`** (older releases used `indonesia-fire-intelligence`). The ZIP file name carries a date and changes between releases, so the commands below find the newest `FireWorks-*.zip` in Downloads instead of hard-coding a name.

> **Status note (P3.2a.4).** The second Windows run (release P3.2a.3: 1150 passed, 13 skipped, 6 failed, everything else PASS) and the corrections it caused are in `docs/P3_2A4_WINDOWS_FINDINGS.md`. The folders and file name in section A below are those of the P3.2a.4 re-test.

> **Status note (P3.2a.3).** Windows evidence for P3.2a.2 now exists and is summarised, with the root cause of its one failed test and the explanation of every skipped test, in `docs/P3_2A3_WINDOWS_FINDINGS.md`.

> **Status note (P3.2a.2).** Sections 2, 4 and 7 below describe the Suomi NPP cutoff of 2 Nov 2026 15:40 UTC, which is now in the past: read them as history of that event; whether your own `.env` carries the right `SOURCE_RETIREMENTS` is for you to check with `python -m scripts.check_config` (it prints no secret). Nothing in P3.2a.2 changes ingestion, freshness thresholds or source ids.

## A. Release acceptance on Windows: clean install in a NEW folder (P3.2a.2)
**Why:** the release was built and tested on Linux only. Nothing below has been run on Windows by the assistant: **a Windows result exists only when you run it and send back the report.** Do this in a folder that is **not** your development folder; it uses a **temporary database**, an **empty** NASA key and **no scheduler**, so it can never touch your real data or contact NASA.

**What the assistant could and could not establish before you run it (MEASURED on the Linux sandbox, 2026-11-06):**
| Item | Result |
|---|---|
| Binary wheels for the pinned backend packages on Windows x64, Python 3.14 | available for all pins except `uvloop`, which has no Windows wheel and is **not required there** (its marker in `uvicorn[standard]` excludes win32). Availability of the wheels only: **not an installation** |
| `colorama` (Windows-only dependency) | now pinned with a Windows marker in `constraints.txt` (it was unpinned before) |
| `frontend/package-lock.json` | contains the native packages for `win32-x64` (esbuild, rollup); lock file version 3 |
| Node / npm in the sandbox | Node 22.22.2, npm 10.9.7 (**not** your 24.22.1 / 11.19.1): the frontend suite and build pass there, which says nothing about Node 24 |
| Python in the sandbox | 3.12.3 (**not** your 3.14.8) |

**Step A1: check the ZIP you received (PowerShell).** The `.sha256` file holds `<hash>  <file name>`, so compare its FIRST word, not the whole line (P3.2a.3 correction)
```powershell
$zip  = "$HOME\Downloads\FireWorks-p3-2a4-20261120.zip"          # adjust only if your file is elsewhere
$want = (Get-Content -LiteralPath "$zip.sha256" -TotalCount 1).Split(' ')[0].ToLower()
$got  = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower()
$got; $want
if ($got -eq $want) { "MATCH" } else { "MISMATCH - STOP" }
```
**Step A2: extract into a NEW folder that does not exist yet (never over your project; this procedure never deletes an existing folder: P3.2a.3 correction)**
```powershell
$dst = "C:\fw-acceptance4"
if (Test-Path -LiteralPath $dst) { throw "$dst already exists - choose another folder" }
Expand-Archive -LiteralPath $zip -DestinationPath $dst
cd "$dst\FireWorks\backend"
```
**Step A3: run the acceptance check (one command; allow several minutes: it installs packages and runs both test suites)**
```powershell
$work = "C:\fw-check4"                                   # must NOT exist: the check removes <work>\venv if it exists (P3.2a.3 correction)
if (Test-Path -LiteralPath $work) { throw "$work already exists - use a new folder" }
$env:NO_PROXY = "127.0.0.1,localhost"; $env:PYTHONIOENCODING = "utf-8"
py -3.14 -m scripts.clean_install_check --work-dir $work
```
(Use the interpreter whose version you want evidenced: `py -3.14` for 3.14.x. If `py -3.14` is not found, run `py -0p` to list the installed ones.) It prints each step as `[PASS]` / `[FAIL]` and writes `clean_install_report.txt` into the work folder: manifest intact, new venv, `pip install -r requirements-dev.txt -c constraints.txt`, `pip check`, `pip freeze` vs `constraints.txt`, full `pytest`, `scripts.e2e_smoke`, API start on a temporary database and `GET /api/health`, `npm ci`, `npm test`, `npm run build`, Vite dev server serving `/`, `/favicon.svg` and a module. It never reads `backend\.env` (it overrides `FIRMS_MAP_KEY`, `INGEST_TOKEN`, `DATABASE_PATH` and `SCHEDULER_ENABLED` for every child) and leaves your real database alone. Stop with Ctrl+C if you must; re-run with a fresh `--work-dir`.
**Step A4 (optional, only if A3 fails and you want to see which command): the same steps by hand**
```powershell
cd "$dst\FireWorks\backend"
py -3.14 -m venv "$env:TEMP\fw-venv"; & "$env:TEMP\fw-venv\Scripts\python.exe" -m pip install -r requirements-dev.txt -c constraints.txt
& "$env:TEMP\fw-venv\Scripts\python.exe" -m pip check
& "$env:TEMP\fw-venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider
$env:FIRMS_MAP_KEY=""; $env:INGEST_TOKEN=""; $env:SCHEDULER_ENABLED="false"; $env:DATABASE_PATH="$env:TEMP\fw-temp.db"
& "$env:TEMP\fw-venv\Scripts\python.exe" -m uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8010       # other window: Invoke-RestMethod http://127.0.0.1:8010/api/health
cd ..\frontend; npm ci; npm test; npm run build
```
Close that PowerShell window afterwards (it holds the temporary variables).
**Step A5: what to send back (no secrets)**: `clean_install_report.txt` (it contains no key and no `.env` content; read it once), and the output of `py -3.14 --version`, `node --version`, `npm --version`. Do **not** send `.env`, a key, a token or a database.

**Result matrix (keep results of different environments apart):**
| Environment | Status |
|---|---|
| Linux sandbox, Python 3.12.3, Node 22.22.2 | see the P3.2a.2 report: measured by the assistant |
| Windows 10 Pro 22H2 AMD64, Python 3.14.8, Node 24.22.1, npm 11.19.1: release P3.2a.2 (run by the maintainer) | manifest 215/215, backend 1127 passed / 13 skipped / 1 failed, smoke PASS, API health 200, `npm ci` PASS, frontend 130/130, build PASS, Vite HTTP 200. The one failure was a test-harness defect (see `docs/P3_2A3_WINDOWS_FINDINGS.md`), fixed in P3.2a.3 |
| Same machine, release P3.2a.3 (run by the maintainer) | manifest 217/217, backend 1150 passed / 13 skipped / 6 failed, smoke PASS, API health 200, `npm ci` PASS, frontend 130/130, build PASS, Vite PASS. The 6 failures were test-harness defects (child process without `SYSTEMROOT`: WinError 10106; an exact-count assertion on benign hostname events), fixed in P3.2a.4 |
| **Same machine, release P3.2a.4** | **NOT VERIFIED until you send the report from step A3** |
| Browser / WebGL rendering of the map and of the new branding | **NOT VERIFIED** (section 7 checklist; add: the tab shows the FireWorks favicon and title, the sidebar shows the mark, the name and the descriptor, switching theme keeps working and survives a reload) |
| Live NASA ingestion | **NOT VERIFIED** (section 4; never part of the clean-install check) |

## 0. Rotate the NASA key first
An earlier archive of this project contained a real `backend\.env`, and that key was pasted into a chat. Treat it as exposed.
1. Request a new key on NASA's FIRMS map-key page (free; it arrives by e-mail). Do **not** send it to anyone, including the assistant.
2. You will paste it into `backend\.env` yourself in step 2.
3. From now on build ZIPs only with `python -m scripts.make_release` (step 9); a hand-made ZIP is what leaked the key.

## 1. Extract the new ZIP next to your old folder, without overwriting anything
```powershell
$zip = Get-ChildItem "$HOME\Downloads\FireWorks-*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$old = "C:\path\to\your\current\project\folder"        # adjust: whatever your current folder is called
$dst = "C:\path\to\FireWorks-new"                         # a NEW, empty folder
Expand-Archive -Path $zip.FullName -DestinationPath $dst
$new = "$dst\FireWorks"
# the ZIP contains none of your local files; copy them over:
if (Test-Path "$old\backend\.env")  { Copy-Item "$old\backend\.env"  "$new\backend\.env" }
if (Test-Path "$old\backend\data")  { Copy-Item "$old\backend\data\*.db*" "$new\backend\data\" -ErrorAction SilentlyContinue }
if (Test-Path "$old\backend\data\boundaries\*.geojson") { Copy-Item "$old\backend\data\boundaries\*.geojson" "$new\backend\data\boundaries\" }   # the release does not ship boundary data
cd "$new\backend"
```
Back up the `.db` file first if the history matters to you (`Copy-Item "$old\backend\data\fire.db" "$HOME\fire.db.bak"`). Releases that carry a new migration apply it automatically and additively on first start; none of the releases so far deletes or rewrites observations. If you have no boundary file, run `python -m scripts.fetch_boundaries --accept-terms` instead (read `backend\data\boundaries\README.md` first).

## 2. Configure (edit, do not overwrite)
```powershell
if (-not (Test-Path .env)) { Copy-Item ..\.env.example .env }
notepad .env        # set FIRMS_MAP_KEY=<your NEW key>; keep your own INGEST_TOKEN if you use one
```
**Suomi NPP retirement time (change this in an existing `.env` too).** An older `.env` has `SOURCE_RETIREMENTS=VIIRS_SNPP_NRT=2026-11-02T13:00:00Z`. NOAA's *Update #3 - Final Reminder* (issued 30 Oct 2026 14:00 UTC) moved the S-NPP cutoff to **2 Nov 2026 15:40 UTC (22:40 WIB)**. Edit that one line in Notepad so it reads:
```
SOURCE_RETIREMENTS=VIIRS_SNPP_NRT=2026-11-02T15:40:00Z
```
Official source: <https://www.nesdis.noaa.gov/news/update-3-cessation-of-suomi-national-polar-orbiting-partnership-s-npp-data-users-november-02-2026-1540-utc-and-decommissioning-issued-october-30-2026-1400-utc>. This is NOAA's *delivery* cutoff; what the FIRMS API does at that moment is not verified, and NOAA has already changed the time once (1 Nov -> 2 Nov 13:00 -> 2 Nov 15:40), so **re-check the notice before relying on it**. The setting is yours to declare: the application assumes nothing and keeps fetching the product afterwards. Edit with Notepad rather than `Set-Content`: in Windows PowerShell 5.1 `Set-Content -Encoding UTF8` writes a byte-order mark that can corrupt the first variable name in `.env`.

Check that the running server picked it up (step 6): `lifecycle` and `retire_at_utc` of `VIIRS_SNPP_NRT` must show the new time.
```powershell
Select-String -Path .env -Pattern '^CORS_ORIGINS='      # if it shows only http://localhost:5173, edit it to: http://localhost:5173,http://127.0.0.1:5173
```

## 3. Python environment, dependencies, tests
```powershell
Remove-Item Env:FIRMS_MAP_KEY -ErrorAction SilentlyContinue      # an old key in the session would beat .env
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
python -m scripts.check_config          # must say "key format: OK"; it never prints the key
python -m pytest
```
**What to expect from `pytest` (no hard-coded counts: they change with every release):** the last line shows `N passed` and **no `failed` and no `error`**. A few tests are reported as `skipped`: they are the opt-in tests that need your local boundary file; include them deliberately with `$env:FIREWORKS_TEST_REAL_BOUNDARIES = "1"` before `python -m pytest`. The suite never reads your `.env` or your database (see `docs/TESTS.md`). The newest Python the suite was verified on is 3.14.4 (Linux); 3.14.8 and Windows are **NOT VERIFIED**: if something fails there, send the failing test names and the last lines, nothing else.
```powershell
cd ..\frontend
npm ci
npm test                                 # expect: all test files pass, no failures
npm run build                            # a >500 kB chunk warning is expected (maplibre-gl); see README
```

## 4. Live NASA check (read-only, writes nothing)
```powershell
cd ..\backend
python -m scripts.verify_live
```
It prints, per product: rows, rejected rows, newest acquisition, confidence classes, the `satellite` codes and the CSV header. **VIIRS_SNPP_NRT may FAIL or return zero rows after 2 Nov 15:40 UTC: that is exactly the evidence wanted.**

## 5. Start both servers (two separate PowerShell windows)
Window 1:
```powershell
cd "$new\backend"; .\.venv\Scripts\Activate.ps1
uvicorn app.main:get_app --factory --host 127.0.0.1 --port 8000
```
(`python -m uvicorn app.main:create_app --factory ...` starts the same application.) Window 2:
```powershell
cd "$new\frontend"
npm run dev            # open http://localhost:5173  (http://127.0.0.1:5173 also works)
```
To let it fetch by itself set `SCHEDULER_ENABLED=true` in `.env` and restart window 1 (run without `--reload` for long runs).

## 6. Health check
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 6
(Invoke-RestMethod http://127.0.0.1:8000/api/health).data_status
(Invoke-RestMethod http://127.0.0.1:8000/api/health).sources | Format-Table source,state,lifecycle,retire_at_utc,last_attempt_status,latest_acquisition_utc
```
This output contains no secret.

## 7. What to check in the browser (never verified by the assistant)
| Check | Expected |
|---|---|
| Map renders (basemap, points) | points appear; if the basemap is blocked a note says so and points still show; no console errors |
| Times | header/table show **WIB** with the zone; hover shows **UTC**; "newest observation" does not change when you only refresh |
| Status per product | one row per product with state, lifecycle note for SNPP ("Retiring at 02 Nov 2026 22:40 WIB" before the cutoff, "Retired since ..." after), last error visible |
| All retired (optional experiment) | set `SOURCE_RETIREMENTS` for every product to a past time, restart: the table shows the note "Every configured product is declared retired" and the run is never reported as a clean success |
| Province attribution | without a boundary file it says **unavailable** with a reason and nothing is labelled; with a file, coverage shows attributed / outside / pending |
| Filters + CSV export | the table total, the KPIs and the export row count agree for the same filters |
| Error states | stop window 1: the dashboard says the backend is unreachable, keeps the last data visible and recovers when you restart; set a wrong key: *Ingest failed* with the reason, no key in the message |

## 8. What to send back for the next review (no secrets)
- The last lines of `pytest`, `npm test` and `npm run build` (counts only).
- The full output of `python -m scripts.check_config` and `python -m scripts.verify_live` (they print no secret; read them once before sending).
- The `sources | Format-Table` output and `data_status` from step 6, ideally once before and once after 2 Nov 15:40 UTC.
- Screenshots of the header, *Status per product* and the map. Crop out any window that could show `.env`, a terminal with a key, or the browser's address bar with tokens.
- Browser console errors and failed network requests (DevTools, F12), if any.

**Never send:** `backend\.env`, the key, `INGEST_TOKEN`, a database you did not inspect, or any ZIP you made by hand.

## 9. Building a ZIP to share (always with the builder)
```powershell
cd "$new\backend"
python -m scripts.make_release --check-only     # pre-flight: every check, writes nothing
python -m scripts.make_release                  # writes ..\release\FireWorks-<date>.zip only if everything is clean
python -m scripts.make_release --verify ..\release\FireWorks-<date>.zip     # audit a ZIP again (also works on a ZIP somebody sent you)
```
It leaves out `.env`, databases, backups, boundary data, anything in `backend\\data` except its README, temporary folders, `.venv`, `node_modules` and `__pycache__`, refuses anything sensitive or unknown (package-registry tokens, service-account files, key stores, WAL/SHM files, token-shaped strings), and `--verify` also rejects an archive that contains any of those folders (a ZIP with `node_modules` used to pass) (including symlinks and file names that differ only by case), verifies the manifest hashes and never prints a secret. Windows behaviour of the builder is **NOT VERIFIED** (the checks are path-separator independent by design, but they were exercised on Linux only).
