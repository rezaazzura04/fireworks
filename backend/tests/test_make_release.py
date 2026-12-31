"""Priority 0: release hygiene. ORIGIN: added in the FireWorks hardening round (Priority 0/1), not part of the V3 repository suite.
HERMETIC: every project tree here is built in tmp_path from SYNTHETIC files. The only test that looks at the real project tree packages it with
use_env_file=False and environ={}, so it never reads backend/.env or the process environment, and it asserts only what the ZIP may not contain."""
import zipfile
from pathlib import Path

import pytest

from scripts import make_release as mr
from scripts.make_release import Finding, Plan, audit_zip, build, classify, known_secret_values, scan_content, verify_archive, verify_manifest

REAL_ROOT = Path(__file__).resolve().parents[2]
# SYNTHETIC values, assembled at run time so that THIS file does not itself contain a key-shaped literal (the real-tree test below scans it).
REAL_LOOKING_KEY = "0f1e2d3c4b5a6978" + "8796a5b4c3d2e1f0"                # 32 hex characters with many distinct characters: the SHAPE of a MAP_KEY
AWS_SHAPE = "AKIA" + "ABCDEFGHIJKLMNOP"
PRIVATE_BLOCK = "-----BEGIN RSA " + "PRIVATE KEY-----"
OTHER_TOKEN = "synthetic-token-for-release-tests-0001"


def mk_project(tmp_path, **extra) -> Path:
    root = tmp_path / "proj"
    files = {
        "backend/app/__init__.py": "",
        "backend/app/main.py": "print('hello')\n",
        "backend/scripts/__init__.py": "",
        "backend/tests/test_x.py": "KEY = 'TESTKEY_SYNTHETIC_0000'\n",
        "backend/data/.gitkeep": "",
        "frontend/src/main.tsx": "export {}\n",
        "README.md": "# FireWorks\nSet FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE in backend/.env\n",
        ".env.example": "FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE\nINGEST_TOKEN=\n",
        ".gitignore": ".env\n",
    }
    files.update(extra)
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    return root


def run(root, tmp_path, **kw):
    lines: list[str] = []
    out = tmp_path / "out" / "FireWorks.zip"
    code = build(root, out, strict=kw.pop("strict", False), check_only=kw.pop("check_only", False),
                 environ=kw.pop("environ", {}), use_env_file=kw.pop("use_env_file", True), log=lines.append)
    return code, out, "\n".join(lines)


def names(zpath):
    with zipfile.ZipFile(zpath) as z:
        return {i.filename for i in z.infolist()}


# ---------------- name policy ----------------
@pytest.mark.parametrize("rel,expected", [
    ("backend/app/main.py", "include"), (".env.example", "include"), ("README.md", "include"), ("backend/scripts/backup_db.py", "include"),
    ("docs/BACKUP.md", "include"), ("backend/tests/fixtures/SYNTHETIC_provinces.geojson", "include"),
    ("backend/.env", "local"), ("backend/data/fire.db", "local"), ("backend/data/fire.db-wal", "local"), ("backend/data/backups/2026.db", "local"),
    ("backend/data/boundaries/indonesia-38-provinces.geojson", "local"), ("backend/data/boundaries/README.md", "include"), ("package-lock.json", "local"),
    ("fire-backup-before-ingest-20261030-105515.db", "violation"),      # the exact file that reached the V3.1 ZIP
    ("backend/.env.local", "violation"), ("frontend/.env", "violation"), ("old/fire.db", "violation"), ("x/data.sqlite3", "violation"), ("k.pem", "violation"),
    ("backup.bak", "violation"), ("frontend/src/app.js.map", "violation"), ("notes.xyz", "violation"), ("docs/secrets.txt", "violation"),
    ("backend/data/boundaries/x.geojson", "local"), ("somewhere/else.geojson", "violation"),
])
def test_name_classification(rel, expected):
    assert classify(rel)[0] == expected


def test_case_does_not_hide_a_sensitive_file():
    assert classify("Backend/.ENV")[0] != "include" and classify("X/FIRE.DB")[0] == "violation" and classify("BACKUP.SQLITE")[0] == "violation"


def test_strict_mode_turns_local_runtime_files_into_violations():
    assert classify("backend/.env", strict=True)[0] == "violation" and classify("backend/data/fire.db", strict=True)[0] == "violation"
    assert classify("backend/app/main.py", strict=True)[0] == "include"


# ---------------- build ----------------
def test_a_clean_tree_builds_an_archive_that_passes_its_own_audit(tmp_path):
    root = mk_project(tmp_path)
    code, out, log = run(root, tmp_path)
    assert code == 0 and out.exists() and not out.with_name(out.name + ".partial").exists()
    n = names(out)
    assert "FireWorks/README.md" in n and "FireWorks/.env.example" in n and "FireWorks/RELEASE_MANIFEST.txt" in n
    assert all(x.startswith("FireWorks/") for x in n)
    assert audit_zip(out, {}) == []
    manifest = zipfile.ZipFile(out).read("FireWorks/RELEASE_MANIFEST.txt").decode()
    assert "backend/app/main.py" in manifest and manifest.count("\n") >= 5


def test_local_runtime_files_are_left_out_and_reported_but_do_not_fail_the_build(tmp_path):
    root = mk_project(tmp_path, **{"backend/.env": f"FIRMS_MAP_KEY={REAL_LOOKING_KEY}\nINGEST_TOKEN={OTHER_TOKEN}\n", "backend/data/fire.db": b"SQLite format 3\x00" + b"\x00" * 64,
                                  "backend/data/backups/old.db": b"x", "backend/data/boundaries/indonesia-38-provinces.geojson": "{}", "package-lock.json": "{}"})
    code, out, log = run(root, tmp_path)
    assert code == 0, log
    n = names(out)
    assert not any(x.endswith((".env", "fire.db", "old.db", "indonesia-38-provinces.geojson", "package-lock.json")) for x in n)
    for left in ("backend/.env", "backend/data/fire.db", "backend/data/backups/old.db"):
        assert f"left out  {left}" in log
    assert "FIRMS_MAP_KEY" in log and "INGEST_TOKEN" in log                       # NAMES of the compared values are reported ...
    assert REAL_LOOKING_KEY not in log and OTHER_TOKEN not in log                 # ... the values never are


def test_strict_mode_fails_when_a_local_env_file_exists_and_writes_nothing(tmp_path):
    root = mk_project(tmp_path, **{"backend/.env": "SCHEDULER_ENABLED=true\n"})
    code, out, log = run(root, tmp_path, strict=True)
    assert code == 1 and not out.exists() and "REFUSED" in log and "backend/.env" in log


def test_a_backup_database_at_the_project_root_is_refused(tmp_path):
    root = mk_project(tmp_path, **{"fire-backup-before-ingest-20261030-105515.db": b"SQLite format 3\x00"})
    code, out, log = run(root, tmp_path)
    assert code == 1 and not out.exists() and not out.with_name(out.name + ".partial").exists()
    assert "fire-backup-before-ingest-20261030-105515.db" in log and "file-policy" in log


@pytest.mark.parametrize("rel", ["private.pem", "notes.xyz", "frontend/.env", "backend/old.sqlite"])
def test_unexpected_sensitive_or_unknown_files_are_refused(tmp_path, rel):
    code, out, log = run(mk_project(tmp_path, **{rel: "x"}), tmp_path)
    assert code == 1 and not out.exists() and rel in log


def test_an_oversized_file_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, "MAX_FILE_BYTES", 100)
    code, out, log = run(mk_project(tmp_path, **{"docs/big.md": "x" * 500}), tmp_path)
    assert code == 1 and "oversized" in log


def test_a_symlink_is_refused(tmp_path):
    root = mk_project(tmp_path)
    try:
        (root / "link.md").symlink_to(root / "README.md")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available on this platform")
    code, out, log = run(root, tmp_path)
    assert code == 1 and "symlink" in log


# ---------------- content scan ----------------
def test_a_key_pasted_into_a_source_file_is_refused_without_printing_it(tmp_path):
    root = mk_project(tmp_path, **{"backend/app/oops.py": f"# FIRMS_MAP_KEY = {REAL_LOOKING_KEY}\nFIRMS_MAP_KEY = '{REAL_LOOKING_KEY}'\n"})
    code, out, log = run(root, tmp_path)
    assert code == 1 and not out.exists()
    assert "backend/app/oops.py" in log and "key-shaped-32-hex" in log and "secret-assignment" in log
    assert REAL_LOOKING_KEY not in log and REAL_LOOKING_KEY[:10] not in log


def test_placeholders_and_synthetic_literals_are_not_findings():
    assert scan_content(".env.example", b"FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE\nINGEST_TOKEN=\n", {}) == []
    assert scan_content("README.md", b'$env:INGEST_TOKEN = "your-long-random-token"\n', {}) == []
    assert scan_content("backend/tests/test_a.py", b'KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"\nh = {"Authorization": "Bearer wrong-token-value-0000-abc"}\n', {}) == []
    assert scan_content("README.md", b"sha256 97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027\n", {}) == []       # 64-hex digests are not 32-hex keys


def test_a_32_hex_key_is_caught_even_inside_the_test_folders():
    f = scan_content("backend/tests/test_a.py", f'KEY = "{REAL_LOOKING_KEY}"\n'.encode(), {})
    assert [x.rule for x in f] == ["key-shaped-32-hex"]


@pytest.mark.parametrize("line,rule", [("aws = " + AWS_SHAPE, "aws-access-key"), ("t = ghp_" + "a1B2c3D4e5" * 4, "github-token"),
                                       (PRIVATE_BLOCK, "private-key-block"), ("auth: Bearer abcdefghijklmnopqrstuvwxyz0123", "bearer-token")])
def test_vendor_tokens_private_keys_and_bearer_tokens_are_caught(line, rule):
    assert rule in [x.rule for x in scan_content("backend/app/x.py", line.encode(), {})]


def test_the_exact_value_of_a_local_secret_is_caught_anywhere_even_in_prose_or_a_file_name(tmp_path):
    secret = "aZ9-local-token-value-123456"
    root = mk_project(tmp_path, **{"docs/notes.md": f"my token was {secret} yesterday\n", f"docs/{secret}.md": "ok\n"})
    code, out, log = run(root, tmp_path, environ={"INGEST_TOKEN": secret})
    assert code == 1 and log.count("contains-local-secret-value") == 2 and secret not in log


def test_known_secret_values_come_from_env_file_and_environment_and_never_from_placeholders(tmp_path):
    root = mk_project(tmp_path, **{"backend/.env": f"FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE\nINGEST_TOKEN={OTHER_TOKEN}\n"})
    assert known_secret_values(root, {}) == {"INGEST_TOKEN": OTHER_TOKEN}
    assert known_secret_values(root, {"FIRMS_MAP_KEY": REAL_LOOKING_KEY}) == {"INGEST_TOKEN": OTHER_TOKEN, "FIRMS_MAP_KEY": REAL_LOOKING_KEY}
    assert known_secret_values(root, {}, use_env_file=False) == {}


# ---------------- the finished archive is audited, not just the plan ----------------
def test_audit_zip_flags_what_is_really_inside_an_archive(tmp_path):
    z = tmp_path / "bad.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("FireWorks/backend/.env", f"FIRMS_MAP_KEY={REAL_LOOKING_KEY}")
        f.writestr("FireWorks/fire-backup.db", b"x")
        f.writestr("Other/README.md", "x")
        f.writestr("FireWorks/../escape.md", "x")
    rules = {x.rule for x in audit_zip(z, {})}
    assert {"zip-file-policy", "zip-path"} <= rules


def test_build_refuses_and_deletes_the_archive_when_the_final_audit_fails(tmp_path, monkeypatch):
    root = mk_project(tmp_path, **{"backend/.env": "SCHEDULER_ENABLED=true\n"})
    monkeypatch.setattr(mr, "plan_release", lambda root, strict=False: Plan(include=["backend/.env", "README.md"]))     # a bug in the planner must not leak
    code, out, log = run(root, tmp_path)
    assert code == 1 and "failed its own audit" in log and not out.exists() and not out.with_name(out.name + ".partial").exists()


def test_the_release_folder_is_never_packaged_into_the_next_release(tmp_path):
    root = mk_project(tmp_path)
    (root / "release").mkdir()
    (root / "release" / "FireWorks-old.zip").write_bytes(b"PK")
    code, out, log = run(root, tmp_path)
    assert code == 0 and not any("release/" in n for n in names(out))


def test_a_manifest_left_over_from_an_earlier_release_is_regenerated_not_duplicated(tmp_path):
    """Regression found when building from an EXTRACTED release folder: RELEASE_MANIFEST.txt was packaged and generated, giving a duplicate archive entry."""
    import warnings
    root = mk_project(tmp_path, **{"RELEASE_MANIFEST.txt": "stale manifest from an older release\n"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")                      # a 'Duplicate name' UserWarning from zipfile would fail the test
        code, out, log = run(root, tmp_path)
    assert code == 0, log
    with zipfile.ZipFile(out) as z:
        listed = [i.filename for i in z.infolist()]
        assert listed.count("FireWorks/RELEASE_MANIFEST.txt") == 1 and b"stale manifest" not in z.read("FireWorks/RELEASE_MANIFEST.txt")


def test_check_only_writes_nothing(tmp_path):
    code, out, log = run(mk_project(tmp_path), tmp_path, check_only=True)
    assert code == 0 and not out.exists() and "CHECK PASSED" in log


def test_a_folder_that_is_not_the_project_is_an_error(tmp_path):
    code, out, log = run(tmp_path, tmp_path)
    assert code == 2 and "not a FireWorks project folder" in log


def test_main_never_prints_a_secret_value(tmp_path, capsys, monkeypatch):
    root = mk_project(tmp_path, **{"backend/.env": f"FIRMS_MAP_KEY={REAL_LOOKING_KEY}\nINGEST_TOKEN={OTHER_TOKEN}\n", "docs/leak.md": f"{OTHER_TOKEN}\n"})
    monkeypatch.setenv("FIRMS_MAP_KEY", REAL_LOOKING_KEY)
    code = mr.main(["--root", str(root), "--out", str(tmp_path / "o.zip")])
    shown = capsys.readouterr()
    assert code == 1
    assert REAL_LOOKING_KEY not in shown.out + shown.err and OTHER_TOKEN not in shown.out + shown.err


# ---------------- P2 audit of the builder itself: every test below reproduces a CONFIRMED defect of the previous builder ----------------
def _symlink_dir(link: Path, target: Path):
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available on this platform")


def test_a_symlinked_DIRECTORY_is_refused_not_silently_skipped(tmp_path):
    """Previously os.walk neither followed it nor listed it as a file, so the build 'succeeded' and the directory simply vanished (or hid what it pointed at)."""
    root = mk_project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "notes.md").write_text("anything\n")
    _symlink_dir(root / "docs", outside)
    code, out, log = run(root, tmp_path)
    assert code == 1 and not out.exists() and "docs" in log and "symlink" in log


def test_a_symlinked_directory_that_points_at_secrets_is_refused(tmp_path):
    root = mk_project(tmp_path)
    secrets_dir = tmp_path / "elsewhere"
    secrets_dir.mkdir()
    (secrets_dir / "x.env").write_text(f"FIRMS_MAP_KEY={REAL_LOOKING_KEY}\n")
    _symlink_dir(root / "frontend" / "linked", secrets_dir)
    code, out, log = run(root, tmp_path)
    assert code == 1 and not out.exists() and REAL_LOOKING_KEY not in log


def test_paths_that_differ_only_by_case_are_refused_because_they_overwrite_each_other_on_windows(tmp_path):
    root = mk_project(tmp_path)
    (root / "docs").mkdir()
    (root / "docs" / "Guide.md").write_text("one\n")
    (root / "docs" / "guide.md").write_text("two\n")
    if len(list((root / "docs").iterdir())) < 2:
        pytest.skip("this file system is case-insensitive: the two files cannot coexist here (the archive-level test below covers the same rule)")
    code, out, log = run(root, tmp_path)
    assert code == 1 and not out.exists() and "path-collision" in log and "Guide.md" in log
    assert "failed its own audit" not in log                 # refused at the PLAN stage, before any archive exists (the archive audit is a second, independent barrier)


def test_unicode_normalisation_collisions_are_detected_too(tmp_path):
    import unicodedata
    root = mk_project(tmp_path)
    a, b = unicodedata.normalize("NFC", "docs/caf\u00e9.md"), unicodedata.normalize("NFD", "docs/caf\u00e9.md")
    (root / "docs").mkdir()
    (root / a).write_text("one\n")
    (root / b).write_text("two\n")
    if len(list((root / "docs").iterdir())) < 2:
        pytest.skip("this file system normalises names: the two files cannot coexist here")
    code, out, log = run(root, tmp_path)
    assert code == 1 and "path-collision" in log


def _zip_with(path: Path, entries: list[tuple[str, bytes | str]]):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                       # zipfile itself warns about duplicate names; the point here is that WE must catch them
        with zipfile.ZipFile(path, "w") as f:
            for name, data in entries:
                f.writestr(name, data)
    return path


def _manifest(entries: dict[str, bytes], extra: str = "") -> str:
    import hashlib
    return "FireWorks release manifest, built 2026-10-31T00:00:00Z\nsha256  path\n" + "".join(f"{hashlib.sha256(d).hexdigest()}  {p}\n" for p, d in entries.items()) + extra


def _good_archive(path: Path, files: dict[str, bytes] | None = None) -> Path:
    files = files or {"README.md": b"hello\n", "backend/app/main.py": b"print(1)\n"}
    return _zip_with(path, [(f"FireWorks/{p}", d) for p, d in files.items()] + [("FireWorks/RELEASE_MANIFEST.txt", _manifest(files))])


def test_an_archive_with_a_duplicate_member_or_a_case_collision_is_flagged(tmp_path):
    z = _zip_with(tmp_path / "dup.zip", [("FireWorks/README.md", "a"), ("FireWorks/README.md", "b"), ("FireWorks/readme.md", "c")])
    rules = [f.rule for f in audit_zip(z, {})]
    assert "zip-duplicate-member" in rules and "zip-path-collision" in rules


def test_a_clean_archive_with_a_correct_manifest_passes(tmp_path):
    assert audit_zip(_good_archive(tmp_path / "ok.zip"), {}) == []


def test_manifest_hash_mismatch_is_detected_when_content_changes_after_the_manifest_was_written(tmp_path):
    files = {"README.md": b"hello\n", "backend/app/main.py": b"print(1)\n"}
    z = _zip_with(tmp_path / "t.zip", [("FireWorks/README.md", b"TAMPERED\n"), ("FireWorks/backend/app/main.py", files["backend/app/main.py"]), ("FireWorks/RELEASE_MANIFEST.txt", _manifest(files))])
    found = audit_zip(z, {})
    assert [(f.rule, f.path) for f in found] == [("manifest-hash-mismatch", "README.md")]


def test_a_missing_manifest_is_a_finding(tmp_path):
    z = _zip_with(tmp_path / "n.zip", [("FireWorks/README.md", "x")])
    assert [f.rule for f in audit_zip(z, {})] == ["manifest-missing"]


def test_a_file_added_to_the_archive_but_not_to_the_manifest_is_flagged(tmp_path):
    files = {"README.md": b"hello\n"}
    z = _zip_with(tmp_path / "e.zip", [("FireWorks/README.md", files["README.md"]), ("FireWorks/backend/app/extra.py", b"x"), ("FireWorks/RELEASE_MANIFEST.txt", _manifest(files))])
    assert [(f.rule, f.path) for f in audit_zip(z, {})] == [("manifest-missing-entry", "backend/app/extra.py")]


def test_a_manifest_entry_without_a_file_and_a_duplicate_entry_and_a_malformed_line_are_flagged(tmp_path):
    import hashlib
    files = {"README.md": b"hello\n"}
    h = hashlib.sha256(files["README.md"]).hexdigest()
    extra = f"{'0' * 64}  ghost.py\nnot a manifest line\n{h}  README.md\n"
    z = _zip_with(tmp_path / "m.zip", [("FireWorks/README.md", files["README.md"]), ("FireWorks/RELEASE_MANIFEST.txt", _manifest(files, extra))])
    rules = sorted(f.rule for f in audit_zip(z, {}))
    assert rules == ["manifest-duplicate-entry", "manifest-malformed", "manifest-orphan-entry"]


@pytest.mark.parametrize("name", ["FireWorks\\..\\evil.md", "FireWorks/C:/x.md", "/FireWorks/x.md", "FireWorks/../x.md", "FireWorks//x.md", "FireWorks/./x.md", "Other/x.md"])
def test_odd_archive_paths_are_flagged(tmp_path, name):
    z = _zip_with(tmp_path / "p.zip", [(name, "x")])
    assert "zip-path" in [f.rule for f in audit_zip(z, {})]


def test_verify_manifest_works_on_an_open_archive(tmp_path):
    z = _good_archive(tmp_path / "ok.zip")
    with zipfile.ZipFile(z) as f:
        assert verify_manifest(f, {"README.md": b"hello\n", "backend/app/main.py": b"print(1)\n"}) == []


# ---- failure cleanup and refusal behaviour ----
def test_a_stale_partial_file_from_a_crashed_run_is_removed_even_when_the_new_build_is_refused(tmp_path):
    root = mk_project(tmp_path, **{"leak.pem": "x"})
    out = tmp_path / "out" / "FireWorks.zip"
    out.parent.mkdir()
    partial = out.with_name(out.name + ".partial")
    partial.write_bytes(b"garbage from a crashed run")
    lines: list[str] = []
    assert build(root, out, strict=False, check_only=False, environ={}, use_env_file=False, log=lines.append) == 1
    assert not partial.exists() and not out.exists()


def test_a_refused_build_leaves_an_older_release_untouched_and_says_so(tmp_path):
    root = mk_project(tmp_path, **{"leak.pem": "x"})
    out = tmp_path / "out" / "FireWorks.zip"
    out.parent.mkdir()
    out.write_bytes(b"OLD RELEASE")
    lines: list[str] = []
    assert build(root, out, strict=False, check_only=False, environ={}, use_env_file=False, log=lines.append) == 1
    assert out.read_bytes() == b"OLD RELEASE"
    assert "EARLIER run" in "\n".join(lines)


def test_a_write_failure_midway_returns_2_and_leaves_no_partial_and_no_archive(tmp_path, monkeypatch):
    root = mk_project(tmp_path)
    original, calls = zipfile.ZipFile.writestr, {"n": 0}

    def disk_full(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            raise OSError(28, "No space left on device")
        return original(self, *a, **k)

    monkeypatch.setattr(zipfile.ZipFile, "writestr", disk_full)
    code, out, log = run(root, tmp_path)
    assert code == 2 and "I/O ERROR" in log and not out.exists() and not out.with_name(out.name + ".partial").exists()


def test_a_write_failure_never_damages_an_older_release_at_the_same_path(tmp_path, monkeypatch):
    root = mk_project(tmp_path)
    out = tmp_path / "out" / "FireWorks.zip"
    out.parent.mkdir()
    out.write_bytes(b"OLD RELEASE")
    monkeypatch.setattr(zipfile.ZipFile, "writestr", lambda self, *a, **k: (_ for _ in ()).throw(OSError(5, "I/O error")))
    lines: list[str] = []
    assert build(root, out, strict=False, check_only=False, environ={}, use_env_file=False, log=lines.append) == 2
    assert out.read_bytes() == b"OLD RELEASE" and not out.with_name(out.name + ".partial").exists()


def test_an_output_path_that_is_a_directory_returns_2_without_leaving_a_partial(tmp_path):
    root = mk_project(tmp_path)
    out = tmp_path / "adir.zip"
    out.mkdir()
    lines: list[str] = []
    assert build(root, out, strict=False, check_only=False, environ={}, use_env_file=False, log=lines.append) == 2
    assert not out.with_name(out.name + ".partial").exists()


def test_a_manifest_that_does_not_match_the_archive_stops_the_build_and_removes_it(tmp_path, monkeypatch):
    """The builder's own final audit verifies the manifest. Simulate corruption between hashing and writing (a bug, a flaky disk, a race): the bytes that reach the
    archive differ from the bytes the manifest was computed from."""
    root = mk_project(tmp_path)
    original = zipfile.ZipFile.writestr

    def corrupting(self, zinfo_or_arcname, data, *a, **k):
        if str(zinfo_or_arcname).endswith("/README.md"):
            data = b"corrupted on the way to the archive\n"
        return original(self, zinfo_or_arcname, data, *a, **k)

    monkeypatch.setattr(zipfile.ZipFile, "writestr", corrupting)
    code, out, log = run(root, tmp_path)
    assert code == 1 and "manifest-hash-mismatch" in log and "failed its own audit" in log
    assert not out.exists() and not out.with_name(out.name + ".partial").exists()


# ---- --verify ----
def test_verify_accepts_a_release_built_by_the_builder_and_rejects_a_tampered_copy(tmp_path):
    root = mk_project(tmp_path)
    code, out, log = run(root, tmp_path)
    assert code == 0
    lines: list[str] = []
    assert verify_archive(out, environ={}, use_env_file=False, root=root, log=lines.append) == 0 and "VERIFY OK" in "\n".join(lines)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(out) as src, zipfile.ZipFile(tampered, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            dst.writestr(info.filename, b"CHANGED\n" if info.filename.endswith("README.md") else data)
    lines.clear()
    assert verify_archive(tampered, environ={}, use_env_file=False, root=root, log=lines.append) == 1 and "manifest-hash-mismatch" in "\n".join(lines)


def test_verify_returns_2_for_a_missing_or_corrupt_file(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"this is not a zip")
    assert verify_archive(bad, environ={}, use_env_file=False, root=mk_project(tmp_path), log=lambda m: None) == 2
    assert verify_archive(tmp_path / "nope.zip", environ={}, use_env_file=False, root=mk_project(tmp_path / "x"), log=lambda m: None) == 2


def test_verify_never_prints_a_secret_found_inside_an_archive(tmp_path, capsys, monkeypatch):
    root = mk_project(tmp_path)
    leaked = _good_archive(tmp_path / "leak.zip", {"README.md": f"token {OTHER_TOKEN}\n".encode()})
    monkeypatch.setenv("INGEST_TOKEN", OTHER_TOKEN)
    code = mr.main(["--root", str(root), "--verify", str(leaked)])
    shown = capsys.readouterr()
    assert code == 1 and OTHER_TOKEN not in shown.out + shown.err and "contains-local-secret-value" in shown.out


def test_two_generations_of_release_build_cleanly_from_the_extracted_folder(tmp_path):
    """Build, extract, build again from the extracted folder (it contains RELEASE_MANIFEST.txt): the second archive is valid, has one manifest and verifies."""
    code, first, _ = run(mk_project(tmp_path), tmp_path)
    assert code == 0
    extracted = tmp_path / "extracted"
    with zipfile.ZipFile(first) as z:
        z.extractall(extracted)
    second_root = extracted / "FireWorks"
    out2 = tmp_path / "second.zip"
    assert build(second_root, out2, strict=False, check_only=False, environ={}, use_env_file=False, log=lambda m: None) == 0
    with zipfile.ZipFile(out2) as z:
        names = [i.filename for i in z.infolist()]
    assert len(names) == len(set(names)) and names.count("FireWorks/RELEASE_MANIFEST.txt") == 1
    assert verify_archive(out2, environ={}, use_env_file=False, root=second_root, log=lambda m: None) == 0


# ---------------- the REAL project tree (works in a clean checkout AND in a developer folder full of .env / .db / backups) ----------------
def _gitignored(rel: str, patterns: list[str]) -> bool:
    """Minimal .gitignore matcher for the patterns this project uses (basename globs, anchored '/x', 'dir/' prefixes, path globs, '!' negation)."""
    import fnmatch
    ignored = False
    for pat in patterns:
        neg = pat.startswith("!")
        pat = pat[1:] if neg else pat
        if pat.endswith("/"):
            hit = rel.startswith(pat) or f"/{pat}" in f"/{rel}"
        elif pat.startswith("/"):
            hit = fnmatch.fnmatch(rel, pat[1:])
        elif "/" in pat:
            hit = fnmatch.fnmatch(rel, pat)
        else:
            hit = fnmatch.fnmatch(rel.rsplit("/", 1)[-1], pat)
        if hit:
            ignored = not neg
    return ignored


def test_packaging_the_real_projects_source_files_never_ships_secrets_databases_or_backups(tmp_path):
    """HERMETIC with respect to the developer's folder: .env, databases and backups that .gitignore already covers are not inputs to this test (their contents are never read).
    What it proves: (1) nothing the builder would REFUSE is left unprotected by .gitignore; (2) the project's own source files package cleanly and pass the archive audit."""
    patterns = [l.strip() for l in (REAL_ROOT / ".gitignore").read_text().splitlines() if l.strip() and not l.startswith("#")]
    plan = mr.plan_release(REAL_ROOT)
    unprotected = [v for v in plan.violations if not _gitignored(v.path, patterns)]
    assert unprotected == [], "refused by the release builder and NOT covered by .gitignore:\n" + "\n".join(map(str, unprotected))
    copy = tmp_path / "source_only"
    for rel in plan.include:
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        (copy / rel).write_bytes((REAL_ROOT / rel).read_bytes())
    out = tmp_path / "real.zip"
    lines: list[str] = []
    code = build(copy, out, strict=True, check_only=False, environ={}, use_env_file=False, log=lines.append)
    assert code == 0, "\n".join(lines)
    n = names(out)
    assert not [x for x in n if x.lower().endswith((".env", ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".bak", ".pem", ".key", ".map", ".log"))]
    assert not [x for x in n if x.lower().startswith("fireworks/backend/data/boundaries/") and not x.lower().endswith("readme.md")]
    assert "FireWorks/.env.example" in n and "FireWorks/backend/app/main.py" in n and "FireWorks/frontend/src/main.tsx" in n
    assert not any("node_modules/" in x or "__pycache__/" in x or ".pytest_cache/" in x for x in n)


def test_the_gitignore_matcher_used_above_understands_the_patterns_that_matter():
    pats = ["*.db", "*backup*", ".env", ".env.*", "!.env.example", "backend/data/backups/", "/package-lock.json", "release/"]
    for rel in ("fire-backup-before-ingest-20261030-105515.db", "backend/data/fire.db", "backend/.env", "backend/data/backups/x.bin", "package-lock.json", "release/a.zip"):
        assert _gitignored(rel, pats), rel
    for rel in (".env.example", "backend/app/main.py", "frontend/package-lock.json", "README.md"):
        assert not _gitignored(rel, pats), rel


def test_gitignore_protects_the_sensitive_locations_everywhere():
    lines = {l.strip() for l in (REAL_ROOT / ".gitignore").read_text().splitlines() if l.strip() and not l.startswith("#")}
    assert {".env", ".env.*", "!.env.example", "*.db", "*.db-*", "*.sqlite", "*backup*", "release/", "*.pem", "*.key", "*.log"} <= lines


def test_env_example_ships_only_placeholders_and_empty_values():
    text = (REAL_ROOT / ".env.example").read_text()
    assert scan_content(".env.example", text.encode(), {}) == []
    assert "FIRMS_MAP_KEY=PASTE_YOUR_KEY_HERE" in text
    assert any(l.strip() == "INGEST_TOKEN=" for l in text.splitlines())
