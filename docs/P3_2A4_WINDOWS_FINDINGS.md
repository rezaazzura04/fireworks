# P3.2a.4: second Windows run, root causes and corrective release

Written 2026-11-20. Releases **P3.2a.2** (SHA-256 `82ef5ce19c6e9dd7b174a29ea5053f3e04d25c8eb6c0f80de2a3bc66c72b834a`) and **P3.2a.3** (`7801f18975193c01729975e77210fe2d86b8db19128624623dd0b948ae6e2f94`) are **immutable**; their documents are unchanged and this one corrects them by erratum (section 3). This release changes **one test file's harness** and documentation. No engine, API, ingestion, scheduler, migration, database, source ID or P3.2a.1 result was changed (pinned by `tests/test_frozen_p32a1_unchanged.py`).

## 1. Evidence from the Windows run of P3.2a.3 (reported by the maintainer; not re-run by the assistant)
| Item | Result |
|---|---|
| Environment | Windows 10 Pro 22H2, Python 3.14.8, Node 24.22.1, npm 11.19.1 |
| Manifest | 217 of 217 files match |
| Backend | 1150 passed, 13 skipped, **6 failed** (1169 collected) |
| Smoke, API health, `npm ci`, frontend (130), build, Vite | PASS; HTTP 200; PASS; 130 of 130; PASS; PASS |
Not covered: a browser / WebGL rendering, live NASA ingestion (NOT VERIFIED).

## 2. Root causes
**A. Five failures: a child process without `SYSTEMROOT` cannot create a socket object on Windows.** The failing code was `socket.socket(AF_INET, SOCK_STREAM)` / `socket.socket(AF_INET, SOCK_DGRAM)` in a child started by `tests/test_geo_independence.py` with an environment of only `PYTHONPATH` and `PATH`. Windows reported `WinError 10106` (the requested service provider could not be loaded or initialized): Winsock locates its providers through `%SystemRoot%`. Creating a socket object opens no connection; the failure was the child's environment, not the product. By the code, the five tests are the connect scenario and the sendto scenario, each under both platform rules, and "a benign hostname probe does not open the door to a later connection".
**B. One failure: an exact-count assertion.** The test `test_the_pipeline_outputs_do_not_change_when_the_benign_probe_happens_first` required exactly `["socket.gethostname"]`; Windows recorded two events, because shapely calls `platform.system()` at import **and** the scenario made its own probe. Both came from the standard library's `platform.py`. (The mapping of the failure to this test is derived from the code and the reported symptom; the Windows failure output with test ids was not part of the evidence.)
**Classification: both are test-harness defects. No network, database, `.env`, subprocess or geographic event occurred in either.**

## 3. Erratum to `docs/P3_2A3_WINDOWS_FINDINGS.md` (kept unchanged; this corrects it)
Section 3, item 1 ("R1 was wrong") was **too broad**. The P3.2a.2 Windows run showed that the two original tests did not need `SYSTEMROOT` (their children created no socket object), but the requirement is **real for any child that creates a socket object**, which the P3.2a.3 tests did. The audit's concern about `SYSTEMROOT` was therefore correct in substance and its retraction was premature. The assertion "exactly one benign event" written in P3.2a.3 was also an unjustified assumption about how often the standard library calls `socket.gethostname`.

## 4. The fix (test harness only: `tests/test_geo_independence.py`)
* **Child environment = allowlist**: `PYTHONPATH`, `PATH` and, on Windows only, `SYSTEMROOT` (either spelling). Nothing else of the parent's environment is passed (no key, token, database path); a test may add synthetic decoys explicitly. On Windows without `SYSTEMROOT` the test **fails at once with a diagnostic** naming Winsock and WinError 10106.
* **Benign hostname events need provenance, not a count.** An event is accepted only if it is `socket.gethostname`, on Windows, and its **immediate caller is the function `_node` of the standard library's `platform.py`** (module name **and** file path checked). The hook records for each such event the chain of `platform.py` frames and the first caller outside it, e.g. `{"event": "socket.gethostname", "chain": ["_node", "system"], "caller": "shapely"}`. **Any number** of events is accepted; **each** must have valid provenance. A different function of `platform.py`, a user function, a file merely named `platform.py` elsewhere, another event name (even from `_node`), or another OS is a failure. This is not a module-name allowlist.
* **The hook is installed before anything else**, and still records **and blocks** (`PermissionError`) `socket.*`, `sqlite3.*`, `subprocess.*` and `os.system`. To provoke `connect` / `sendto`, a scenario needs a socket **object**; it gets one through an explicit, scoped **creation window** (`ALLOW_SOCKET_CREATION`, which allows only the event `socket.__new__`), recorded separately as `setup_events`. **Inside** the window connect, sendto and DNS are still failures (tested), the window closes afterwards (tested), and the real pipeline never opens it (tested).
* **No network is reached, and it is proven rather than assumed**: the parent test process holds a real loopback TCP listener and UDP socket; the child's `connect` / `sendto` are blocked by the hook (`PermissionError`, not a refusal by the OS) and the listeners then show **no connection and no datagram ever arrived**.
* Unchanged: the static ban on importing `socket`, `sqlite3`, `urllib`, `http`, `httpx`, `subprocess`, `app`, `dotenv` in `geo/` and the geo scripts; the decoy `.env` / database detection; the classification and false-assignment checks.

## 5. Regression tests and mutation evidence
`tests/test_geo_independence.py` grew from 33 to 47 tests: the allowlist on Windows (simulated and real), the diagnostic when `SYSTEMROOT` is missing, no secrets in the real child environment, the simulated Windows chain with its provenance, any number of probes with valid provenance, the real `platform.system()` / `platform.node()` calls, the rejection of every non-benign variant, DNS and connection helpers, socket creation outside the window, connect and sendto with real loopback listeners, the window's limits, database and subprocess blocking, decoy `.env` / database detection, the truth table of the exception, the static ban, identical classification with and without probes, the engine unable to use a socket, and a validator that rejects every malformed provenance. **21 mutants of the harness** (benign for any event / platform / caller / function, no blocking, `sqlite3` unwatched, unchecked file, `socket` module always tolerated, dropped detection, dropped static-ban entries, a window that never closes or allows connect, `SYSTEMROOT` dropped, the whole parent environment passed, missing `SYSTEMROOT` not failing, provenance not recorded or not validated, the pipeline opening the window) were run; the first run caught 18, three survived, tests were added for them and **all 21 are now caught**.

## 6. The 13 skipped tests on Windows
Accounting (P3.2a.3, Windows): 1150 passed + 13 skipped + 6 failed = **1169** = Linux 1162 passed + 7 skipped. 1162 - 6 (skipped only on Windows) - 6 (failed) = 1150: the same six conditional skips as in the previous Windows run, so the **count** of 13 is confirmed twice.
**What is observed and what is not:** the Windows runs delivered **counts only**; the skip reasons printed by `pytest -rs` on Windows have **not** been seen. The list below separates what was **measured on Linux** from what is **derived from the skip conditions in the code**. The command that turns the derived part into observed facts is in the re-test instructions (read-only, runs only the seven files that contain these tests).
**Seven that are skipped on both OSs (MEASURED on Linux with `-rs`; opt-in tests that need data that is never shipped):**
| # | Test | Reason |
|---|---|---|
| 1-3 | `test_boundaries.py` lines 103, 111, 122 | opt-in local-data test: needs the fetched 38-province file and `FIREWORKS_TEST_REAL_BOUNDARIES=1` |
| 4-5 | `test_boundaries_public.py` lines 107, 119 | the same |
| 6 | `test_qualification.py` line 112 | the same |
| 7 | `test_geo_realworld_eval.py` line 113 | opt-in: needs the offline Natural Earth / legacy reference files (`FIREWORKS_GEO_REFDATA_DIR`) |
**Six that are skipped only on Windows (DERIVED from the code's skip conditions; NOT yet observed on Windows):**
| # | Test | Skip condition in the code | Applies when |
|---|---|---|---|
| 8 | `test_clean_install_check.py::test_a_started_server_is_reachable_and_stop_tree_kills_it_and_its_child` | `skipif(os.name == "nt")` | always on Windows (POSIX process-group branch) |
| 9 | `test_make_release.py::test_a_symlink_is_refused` | creating a symlink raises `OSError` -> skip | Windows without Developer Mode / administrator |
| 10 | `test_make_release.py::test_a_symlinked_DIRECTORY_is_refused_not_silently_skipped` | same | same |
| 11 | `test_make_release.py::test_a_symlinked_directory_that_points_at_secrets_is_refused` | same | same |
| 12 | `test_make_release.py::test_paths_that_differ_only_by_case_are_refused_because_they_overwrite_each_other_on_windows` | skip when the two files cannot coexist | NTFS default (case-insensitive) |
| 13 | `test_release_hygiene_p32a2.py::test_gitignore_covers_secrets_databases_backups_wal_exports_and_release_archives` | `skipif(shutil.which("git") is None ...)` | `git` not on that machine's PATH |
**Acceptance rule for the re-test** (unchanged in strictness): passed + skipped + failed = **1188** (this release on Linux: 1181 passed + 7 skipped, MEASURED); **failed = 0**; **every skipped test must be one of the 13 above**, and a skip that is not on this list is a FAIL until explained. If the derivation holds, the same Windows machine gives **1175 passed, 13 skipped, 0 failed**. A skip reason seen on Windows that differs from the derived one in rows 8-13 is reported and corrected here by erratum, not hidden.

## 7. Still NOT VERIFIED for this release on Windows
The whole of P3.2a.4 until the maintainer sends the report of the clean-install check and the skip-reason output; a browser / WebGL rendering; live NASA ingestion; Windows 11 (the evidence is Windows 10); the `taskkill` branch beyond what the Windows runs showed.
