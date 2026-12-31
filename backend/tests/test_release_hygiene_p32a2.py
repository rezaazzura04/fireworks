"""P3.2a.2 release hygiene. ORIGIN: added in P3.2a.2 after an empirical audit of the P3.2a.1 verifier: archives holding frontend/node_modules, backend/.venv, __pycache__, release/, a data export in backend/data,
a temporary folder, an npm auth line in .npmrc or a service-account file were ACCEPTED (reproduced against the baseline builder). Each of those is now refused, and the working-tree behaviour that developers rely on
(local node_modules / .venv / .env / databases do not break a build) is pinned too. HERMETIC: SYNTHETIC trees and archives in tmp_path; token-shaped values are assembled at run time so this file is not itself flagged."""
import hashlib
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from scripts import make_release as mr
from tests.test_make_release import mk_project, names, run

NPM_TOKEN = "npm_" + "9aF3kLq0ZxV8mN2bR7tY1cE5hJ4uW6sD3gP2"            # npm-token shape
PYPI_TOKEN = "pypi-" + "AgEIcHlwaS5vcmcCJGFiY2RlZi0xMjM0NTY3ODkw"
GOOGLE_KEY = "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q"
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "dBjftJeZ4CVPmB92K27uhbUJU1p1r"
LONG_SECRET = "Zx9Qv7Lm3Rt5Yb8Nc2Hd"


def make_zip(tmp_path: Path, extra: dict, drop: tuple = ()) -> Path:
    """A well-formed archive (valid manifest) around a few clean files plus `extra` (rel path -> bytes/str)."""
    base = {"backend/app/main.py": "print('x')\n", "README.md": "# FireWorks\n", ".env.example": "FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE\n"}
    for d in drop:
        base.pop(d, None)
    base.update(extra)
    z = tmp_path / "FireWorks-test.zip"
    members = {k: (v if isinstance(v, bytes) else v.encode()) for k, v in base.items()}
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, data in members.items():
            zf.writestr(f"FireWorks/{rel}", data)
        man = "FireWorks release manifest, test\nsha256  path\n" + "".join(f"{hashlib.sha256(d).hexdigest()}  {p}\n" for p, d in sorted(members.items()))
        zf.writestr("FireWorks/RELEASE_MANIFEST.txt", man)
    return z


def rules(zpath: Path) -> set:
    return {f.rule for f in mr.audit_zip(zpath, {})}


def test_a_clean_synthetic_archive_passes_so_the_hostile_cases_below_fail_for_the_right_reason(tmp_path):
    assert mr.audit_zip(make_zip(tmp_path, {}), {}) == []


@pytest.mark.parametrize("rel, content, rule", [
    ("frontend/node_modules/left-pad/index.js", "module.exports=1\n", "zip-file-policy"),
    ("backend/.venv/Lib/site-packages/x.py", "x=1\n", "zip-file-policy"),
    ("backend/venv/bin/activate.txt", "x\n", "zip-file-policy"),
    ("backend/app/__pycache__/x.cpython-312.txt", "x\n", "zip-file-policy"),
    ("backend/.pytest_cache/README.md", "x\n", "zip-file-policy"),
    ("release/inner.txt", "x\n", "zip-file-policy"),
    ("frontend/dist/assets/index.js", "x\n", "zip-file-policy"),
    (".git/config", "x\n", "zip-file-policy"),
    ("backend/data/observations_export.csv", "lat,lon\n1,2\n", "zip-file-policy"),
    ("backend/data/dump.json", '{"a": 1}\n', "zip-file-policy"),
    ("backend/data/notes.txt", "x\n", "zip-file-policy"),
    ("backend/tmp/test_result.json", '{"a": 1}\n', "zip-file-policy"),
    ("backend/tests/temp/out.txt", "x\n", "zip-file-policy"),
    ("pytest-of-root/pytest-0/x.txt", "x\n", "zip-file-policy"),
    ("backend/data/fire.sqlite-wal", b"x", "zip-file-policy"),
    ("backend/data/fire.sqlite3-shm", b"x", "zip-file-policy"),
    ("backend/data/fire.db-wal", b"x", "zip-file-policy"),
    ("backend/service-account.json", '{"private_key_id": "abc"}\n', "zip-file-policy"),
    ("deploy/serviceaccount.json", "{}\n", "zip-file-policy"),
    (".netrc", "machine x login a password hunter2hunter2\n", "zip-file-policy"),
    (".pypirc", "[pypi]\n", "zip-file-policy"),
    ("keystore/app.keystore", b"x", "zip-file-policy"),
    ("backend/api_key.txt", "abc\n", "zip-file-policy"),
    ("backend/token.json", "{}\n", "zip-file-policy"),
    ("fire-backup-20261103.db", b"x", "zip-file-policy"),
    ("backend/.env", "FIRMS_MAP_KEY=whatever\n", "zip-file-policy"),
    ("backend/.env.local", "A=b\n", "zip-file-policy"),
])
def test_hostile_archive_members_are_refused(tmp_path, rel, content, rule):
    assert rule in rules(make_zip(tmp_path, {rel: content})), rel


@pytest.mark.parametrize("rel, content, rule", [
    ("frontend/.npmrc", f"//registry.npmjs.org/:_authToken={NPM_TOKEN}\n", "package-registry-credential"),
    ("frontend/.npmrc", "_auth=Zm9vOmJhcjEyMzQ1Njc4OQ==\n", "package-registry-credential"),
    ("docs/NOTES.md", f"token {NPM_TOKEN}\n", "npm-token"),
    ("docs/NOTES.md", f"upload with {PYPI_TOKEN}\n", "pypi-token"),
    ("docs/NOTES.md", f"key {GOOGLE_KEY}\n", "google-api-key"),
    ("docs/NOTES.md", f"jwt {JWT}\n", "jwt"),
    ("backend/settings.ini", f"password = {LONG_SECRET}\n", "secret-assignment"),
    ("backend/settings.yml", f"api_key: {LONG_SECRET}\n", "secret-assignment"),
    ("backend/settings.toml", f'secret = "{LONG_SECRET}"\n', "secret-assignment"),
])
def test_credential_content_is_refused_even_in_a_well_formed_archive(tmp_path, rel, content, rule):
    assert rule in rules(make_zip(tmp_path, {rel: content})), (rel, content[:30])


def test_placeholders_and_environment_references_are_not_credentials(tmp_path):
    ok = {"frontend/.npmrc": "//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n", "backend/settings.ini": "password = ${DB_PASSWORD}\ntoken = PASTE_YOUR_TOKEN_HERE\n",
          "docs/NOTES.md": "Create a token at the registry and keep it in an environment variable.\n"}
    assert mr.audit_zip(make_zip(tmp_path, ok), {}) == []


@pytest.mark.parametrize("rel", ["backend/data/README.md", "backend/data/.gitkeep", "backend/data/boundaries/README.md", "frontend/public/favicon.svg", "frontend/src/styles/tokens.css", "frontend/src/theme/theme.ts",
                                 "docs/results/geo_eval_p32a1_freeze.json", "backend/tests/pins/core_files_p32a.txt", "backend/app/auth.py", "docs/TOKENS.md", "backend/geo/real_world_sets.py",
                                 "backend/tests/fixtures/SYNTHETIC_provinces.geojson", "frontend/src/assets/mark.svg"])
def test_legitimate_project_files_are_still_included(rel):
    assert mr.classify(rel)[0] == "include", rel


@pytest.mark.parametrize("rel", ["backend/data/export.csv", "backend/data/notes.json", "backend/tmp/x.json", "backend/tests/scratch/x.txt", "backend/data/fire.sqlite-wal"])
def test_runtime_data_and_temporary_files_are_local_only_in_a_working_tree_and_fail_in_strict_mode(rel):
    assert mr.classify(rel)[0] in ("local", "violation")
    assert mr.classify(rel, strict=True)[0] == "violation"


def test_a_developers_working_tree_still_builds_with_local_folders_and_files_present(tmp_path):
    """node_modules, .venv, __pycache__, a real-looking .env, a database, a backup, a data export and a tmp folder are all left out without breaking the build."""
    root = mk_project(tmp_path, **{"backend/.env": "FIRMS_MAP_KEY=" + "0f1e2d3c4b5a6978" + "8796a5b4c3d2e1f0" + "\n", "backend/data/fire.db": b"x", "backend/data/export.csv": "lat,lon\n1,2\n",
                                   "backend/tmp/out.json": "{}\n", "frontend/node_modules/x/index.js": "x\n", "backend/.venv/Lib/x.py": "x\n", "backend/app/__pycache__/m.pyc": b"x"})
    code, out, log = run(root, tmp_path, use_env_file=True)
    assert code == 0, log
    got = names(out)
    assert "FireWorks/backend/app/main.py" in got
    assert not any(n.endswith(("/.env", "fire.db", "export.csv")) or "node_modules" in n or ".venv" in n or "/tmp/" in n for n in got)
    assert "0f1e2d3c4b5a6978" not in log
    strict_code, _, strict_log = run(root, tmp_path / "s", strict=True, use_env_file=True)
    assert strict_code == 1 and "backend/data/export.csv" in strict_log and "backend/tmp/out.json" in strict_log


def test_the_scan_covers_the_staging_tree_only_not_local_files_that_are_left_out(tmp_path):
    """A secret-looking local file that the builder leaves out must neither be scanned nor reported (no false positives from the working directory)."""
    root = mk_project(tmp_path, **{"backend/data/export.csv": f"password = {LONG_SECRET}\n", "backend/tmp/n.txt": f"token {NPM_TOKEN}\n", "backend/.env": f"INGEST_TOKEN={LONG_SECRET}\n"})
    code, out, log = run(root, tmp_path, use_env_file=False)
    assert code == 0, log
    assert NPM_TOKEN not in log and LONG_SECRET not in log


def test_the_verifier_cli_refuses_a_hostile_archive_and_accepts_the_clean_one(tmp_path):
    bad = make_zip(tmp_path, {"frontend/node_modules/x/index.js": "x\n"})
    lines: list = []
    assert mr.verify_archive(bad, log=lines.append) == 1 and any("generated / vendored folder" in l for l in lines)
    clean_dir = tmp_path / "c"
    clean_dir.mkdir()
    lines2: list = []
    assert mr.verify_archive(make_zip(clean_dir, {}), log=lines2.append) == 0


# ---------------- .gitignore ----------------
GITIGNORE = Path(__file__).resolve().parent.parent.parent / ".gitignore"


@pytest.mark.skipif(shutil.which("git") is None or not GITIGNORE.exists(), reason="git or .gitignore not available")
def test_gitignore_covers_secrets_databases_backups_wal_exports_and_release_archives(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    shutil.copy(GITIGNORE, repo / ".gitignore")
    must_ignore = ["backend/.env", ".env.local", "backend/data/fire.db", "backend/data/fire.db-wal", "backend/data/fire.sqlite", "backend/data/fire.sqlite-wal", "backend/data/fire.sqlite3-shm",
                   "fire-backup-before-ingest.db", "backup/2026-11-03.sql", "db-backup.zip", "dump.sql.gz", "backend/data/backups/x.db", "backend/data/export.csv", "backend/data/notes.json",
                   "backend/data/boundaries/indonesia-38-provinces.geojson", "FireWorks-p3-2a2-20261104.zip", "stray.zip", "frontend/node_modules/a/b.js", "backend/.venv/Scripts/python.exe",
                   "release/FireWorks-x.zip", "service-account-prod.json", ".netrc", ".pypirc", "id_rsa", "x.pem", "x.keystore", "backend/tmp/a.json", "tmp/a.txt", "backend/app/__pycache__/m.pyc"]
    must_track = [".env.example", "backend/data/README.md", "backend/data/.gitkeep", "backend/data/boundaries/README.md", "backend/app/main.py", "frontend/public/favicon.svg", "docs/results/a.json"]
    for rel in must_ignore:
        r = subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=repo)
        assert r.returncode == 0, f"not ignored: {rel}"
    for rel in must_track:
        r = subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=repo)
        assert r.returncode == 1, f"wrongly ignored: {rel}"
