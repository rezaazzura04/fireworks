# P3.2a.3: Windows findings, root cause and corrective release

Written 2026-11-09. Release P3.2a.2 (`FireWorks-p3-2a2-20261106.zip`, SHA-256 `82ef5ce19c6e9dd7b174a29ea5053f3e04d25c8eb6c0f80de2a3bc66c72b834a`) is **immutable**: it stays as the evidence of what was released and tested. This release changes **one test file's harness** and documentation. No engine, API, ingestion, scheduler, migration, database, source ID or P3.2a.1 result was changed (pinned by `tests/test_frozen_p32a1_unchanged.py`).

## 1. Evidence from the first real Windows run (reported by the maintainer; not re-run by the assistant)
| Item | Result |
|---|---|
| Environment | **Windows 10 Pro 22H2**, AMD64 (the plan said Windows 11; the evidence is for this machine), Python 3.14.8, Node 24.22.1, npm 11.19.1 |
| Manifest | 215 of 215 files match |
| Backend | 1127 passed, 13 skipped, **1 failed** (1141 collected) |
| Smoke, API health | PASS; HTTP 200 |
| `npm ci`, frontend tests, build | PASS; 130 of 130; PASS |
| Vite | every HTTP check 200 |
Not covered by any of this: a browser / WebGL rendering, live NASA ingestion. Both stay NOT VERIFIED.

## 2. Root cause of the one failed test
Failed: `tests/test_geo_independence.py::test_a_clean_process_never_imports_the_application_the_database_or_the_network_and_opens_no_secret_file`.
* The test runs the geographic pipeline in a clean child process with a Python **audit hook** and asserted that no event whose name starts with `socket.` occurred.
* On Windows the call chain, proven by the maintainer's stack, is `geo.synthetic` -> `shapely/__init__` -> `platform.system()` -> `platform.uname()` -> `platform._node()` -> `socket.gethostname()`. The recorded event list was exactly `["socket.gethostname"]`: no `socket.connect`, no `socket.sendto`, no other network, DNS, database, file or geographic event, no false geographic assignment.
* `socket.gethostname()` reads the **local machine name** from the operating system. It opens no connection, resolves no name and sends no data. It is how the standard library's `platform` module learns the host name on Windows; on Linux `platform` uses `os.uname()` and raises no socket event, which is why the Linux run never saw it.
* **Classification: a false positive of the test harness, not a product defect.** The rule "any `socket.*` event is forbidden" was written from Linux behaviour and was too coarse.
* **A second assertion in the same test had the same flaw** (inferred from the code, not seen in the Windows output): it also required that the `socket` module not be in `sys.modules`; on Windows `platform._node()` imports it. It is handled by the same explicit condition below.

## 3. Corrections of my own earlier audit (disclosed, not hidden)
1. **R1 was wrong.** The audit predicted that two `test_geo_independence` tests would fail on Windows because the minimal child environment lacks `SYSTEMROOT`. The Windows run shows the child processes started and worked: only the event assertion failed. The prediction is withdrawn; the harness was **not** changed for it.
2. **The skip expectation was incomplete.** The acceptance criteria said "7 skipped on Linux plus 1 POSIX-only test = 8" on Windows. Section 5 shows the complete, code-derived list (13). The criterion is not relaxed by this: it becomes stricter (every skipped test must be on the list; any other skip is a FAIL).

## 4. The fix (test harness only)
`tests/test_geo_independence.py`:
* The hook now **records and blocks** every watched event (`socket.*`, `sqlite3.*`, `subprocess.*`, `os.system`) by raising `PermissionError` (before: record only), so the pipeline physically cannot reach a network, a database or another process.
* There is **exactly one exception**, function `is_benign`: the event `socket.gethostname`, **and** `sys.platform == "win32"`, **and** a stack frame inside the standard library's own `platform.py` (module name `platform` **and** the file equal to `<stdlib>/platform.py`). Any other event, the same event from any other caller, a fake `platform` module elsewhere, or the same event on another OS is a failure.
* The `socket` module may be present in `sys.modules` only when that benign probe happened on Windows.
* The **static ban** on importing `socket`, `sqlite3`, `urllib`, `http`, `httpx`, `subprocess`, `app`, `dotenv` ... in `geo/` and the geo scripts is **unchanged** and has a new test proving its detector still fires.
* The detector of opened secret files also catches a relative `backups/` folder (before: only an absolute `/backups/` path), a strengthening.
* Non-Windows runs assert that no benign event occurred at all.

## 5. The 13 skipped tests on Windows, one by one
Accounting: Linux 1134 passed + 7 skipped = **1141**. Windows 1127 passed + 13 skipped + 1 failed = **1141**. So exactly **6 tests that pass on Linux were skipped on Windows** and 1 failed; the 7 Linux skips are also skipped there.
**The 7 skipped on both** (opt-in, need data that is never shipped; MEASURED on Linux with `-rs`):
| # | Test | Reason |
|---|---|---|
| 1-3 | `test_boundaries.py` lines 103, 111, 122 | opt-in local-data test: needs the fetched 38-province file and `FIREWORKS_TEST_REAL_BOUNDARIES=1` |
| 4-5 | `test_boundaries_public.py` lines 107, 119 | the same |
| 6 | `test_qualification.py` line 112 | the same |
| 7 | `test_geo_realworld_eval.py` line 113 | opt-in: needs the offline Natural Earth / legacy reference files (`FIREWORKS_GEO_REFDATA_DIR`), never shipped |
**The 6 additional on Windows** (INFERRED from the skip conditions in the code, consistent with the totals; to be confirmed with `-rs` output on Windows):
| # | Test | Skip condition in the code | Why it applies on this Windows |
|---|---|---|---|
| 8 | `test_clean_install_check.py::test_a_started_server_is_reachable_and_stop_tree_kills_it_and_its_child` | `skipif(os.name == "nt")` | tests the POSIX process-group branch; the Windows `taskkill` branch is covered only by the real clean-install run |
| 9 | `test_make_release.py::test_a_symlink_is_refused` | `symlink_to` raises `OSError` -> skip | Windows 10 without Developer Mode / administrator cannot create symlinks |
| 10 | `test_make_release.py::test_a_symlinked_DIRECTORY_is_refused_not_silently_skipped` | same (`_symlink_dir`) | same |
| 11 | `test_make_release.py::test_a_symlinked_directory_that_points_at_secrets_is_refused` | same (`_symlink_dir`) | same |
| 12 | `test_make_release.py::test_paths_that_differ_only_by_case_are_refused_because_they_overwrite_each_other_on_windows` | skip when the two files cannot coexist | NTFS is case-insensitive; the archive-level test of the same rule runs |
| 13 | `test_release_hygiene_p32a2.py::test_gitignore_covers_secrets_databases_backups_wal_exports_and_release_archives` | `skipif(shutil.which("git") is None ...)` | applies if `git` is not on the PATH of that machine |
`test_unicode_normalisation_collisions_are_detected_too` is not skipped on NTFS (it does not normalise names). **What these skips leave unverified on Windows:** the builder's refusal of symlinks (verified on Linux), `.gitignore` coverage (verified on Linux with git), and the POSIX server-stop branch. None of them changes the release content.
**Acceptance rule for the re-run:** passed + skipped + failed = **1169** (this release: 1162 passed + 7 skipped on Linux, MEASURED); failed = 0; **every skipped test must be one of the 13 above**, and a skip that is not on this list is a FAIL until explained. Expected on the same Windows machine if the inference holds: **1156 passed, 13 skipped, 0 failed**.

## 6. Regression tests added (all in `tests/test_geo_independence.py`)
The Windows hostname probe (simulated exact chain, and the real `platform._node` when present) is benign; the same probe on `linux`, `darwin`, `cygwin` is a failure and is blocked; `gethostname` from user code is a failure even on Windows; a file merely named `platform.py` elsewhere is not trusted; `socket.connect`, `sendto`, `getaddrinfo`, `gethostbyname`, socket creation and `create_connection` are failures and blocked on both rules; a benign probe does not open the door to a later `connect`; `sqlite3` and `subprocess` access are failures and blocked; opening `.env`, a database, a WAL file or a `backups/` file is detected; the truth table of `is_benign` (one event, one platform, one module); the static import ban still fires; the classification is identical, with no false assignment, with and without the benign probe; the engine cannot use a socket even if it tried. 14 mutants of the harness (benign for every event / platform / caller, no blocking, sqlite3 unwatched, unchecked `platform` file, `socket` module always tolerated, dropped detection, dropped static ban entries) were all caught except one that edits the main assertion itself.

## 7. Documentation corrections in this release
`docs/WINDOWS_HANDOFF.md` section A: step A1 compares the **first word** of the `.sha256` file; step A2 no longer deletes an existing folder (it stops); step A3 requires a **new** work directory and sets `NO_PROXY` and `PYTHONIOENCODING`; the result matrix records the P3.2a.2 Windows result and keeps P3.2a.3's as **NOT VERIFIED**.

## 8. Still NOT VERIFIED for this release on Windows
The whole of P3.2a.3 until the maintainer sends the report of the clean-install check; the `taskkill` branch beyond what the P3.2a.2 run showed; a browser / WebGL rendering; live NASA ingestion; Windows 11 (the evidence is Windows 10).
