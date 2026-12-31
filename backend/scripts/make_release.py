"""Build the distribution ZIP of FireWorks, and REFUSE to produce it when anything sensitive would be shipped.

    cd backend
    python -m scripts.make_release                      # writes ../release/FireWorks-<date>.zip (only if every check passes)
    python -m scripts.make_release --check-only         # the same checks, writes nothing (pre-flight)
    python -m scripts.make_release --strict             # also fail when local runtime files (.env, *.db ...) merely exist in the tree
    python -m scripts.make_release --verify X.zip       # audit an EXISTING archive with the same rules; builds nothing
    python -m scripts.make_release --out D:\\x\\FireWorks.zip

Design (fail closed):
 1. Walk the project. Generated/vendored folders (node_modules, caches, venvs, dist, release) are never packaged.
 2. Every other file is classified by NAME FIRST: "include", "local-only" (a known runtime location such as backend/.env, backend/data/*.db,
    backend/data/backups/, the boundary GeoJSON that the licence says not to redistribute) or a VIOLATION (a sensitive-looking file in an
    unexpected place, a symlink, a file type that is not on the allow-list, an oversized file). Unknown means refuse, not "include".
 3. Included files are scanned by CONTENT: key-shaped assignments, 32-hex tokens (the shape of a FIRMS MAP_KEY), vendor tokens, private-key blocks,
    and the exact VALUES of FIRMS_MAP_KEY / INGEST_TOKEN found in your local backend/.env or your process environment.
 4. The ZIP is written to a temporary file, then RE-OPENED and audited member by member with the same rules, plus archive integrity: no duplicate members, no names that
    collide when case is ignored (Windows/macOS), no backslash/drive/parent-reference paths, and every file's SHA-256 must match RELEASE_MANIFEST.txt (and nothing may be missing
    from it or orphaned in it). Only a clean ZIP is renamed into place; any refusal or I/O error leaves no .partial behind, and an older ZIP already at --out is never touched.
    Symbolic links / junctions (files OR directories) and paths that differ only by case are refused, never skipped silently.

The report names the file, the line and the rule. It never prints a secret value (not even part of one). Exit codes: 0 ok, 1 violations (no ZIP
is left behind), 2 usage or I/O error. This script reads backend/.env only to learn which values must not appear anywhere; it never writes it."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

PROJECT_FOLDER = "FireWorks"                      # top-level folder inside the ZIP
MAX_FILE_BYTES = 5 * 1024 * 1024
MANIFEST_NAME = "RELEASE_MANIFEST.txt"

# Never walked, never reported: generated, vendored or the output folder itself.
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", "venv", "env", "dist", "release", ".vite", ".mypy_cache", ".ruff_cache", ".idea", ".vscode"}
SKIP_FILES = {".ds_store"}

# Known runtime locations: legitimate in a working folder, never shipped. Posix paths relative to the project root, matched case-insensitively.
LOCAL_ONLY = [
    (re.compile(r"^backend/\.env$", re.I), "local configuration (holds FIRMS_MAP_KEY)"),
    (re.compile(r"^backend/data/[^/]+\.(db|db-wal|db-shm|db-journal|sqlite3?)$", re.I), "local database"),
    (re.compile(r"^backend/data/backups?/.+", re.I), "local database backup"),
    (re.compile(r"^backend/data/boundaries/[^/]+\.(geojson|json)$", re.I), "boundary data (not redistributed: see backend/data/boundaries/README.md)"),
    # P3.2a.2: backend/data is a RUNTIME folder. Only its README / .gitkeep ship; an export, dump or note dropped there (csv, json, txt ...) is local data, never a release file.
    (re.compile(r"^backend/data/(?!README\.md$|\.gitkeep$|boundaries/README\.md$).+", re.I), "runtime data folder: only README.md / .gitkeep / boundaries/README.md may ship"),
    # P3.2a.2: temporary / scratch folders (test output, pytest temp dirs) are never part of a release, whatever the extension of what they hold.
    (re.compile(r"^(?:.+/)?(?:tmp|temp|scratch|\.tmp|pytest-of-[^/]+)/.+", re.I), "temporary / scratch folder"),
    (re.compile(r"^(backend|frontend)/.+\.log$", re.I), "local log"),
    (re.compile(r"^package-lock\.json$", re.I), "stray npm lock file at the project root (the real one is frontend/package-lock.json)"),
    (re.compile(r"^.+\.(tsbuildinfo)$", re.I), "build cache"),
]

# Sensitive-looking names anywhere else are a violation (this is how a backup .db at the project root reached a ZIP).
SENSITIVE_NAME = re.compile(
    r"(^\.env($|\.)|\.(db|db-wal|db-shm|db-journal|sqlite|sqlite3|bak|dump|pem|key|p12|pfx|jks|kdbx|log|map)$|(^|[_.-])secrets?($|[_.-])|credential|^id_(rsa|dsa|ed25519|ecdsa)"
    # P3.2a.2: WAL/SHM/journal of every SQLite spelling, package-manager and VCS credential files, cloud service-account files, key stores, plain key/token files
    r"|\.(db|sqlite3?)-(wal|shm|journal)$|^\.?(netrc|pypirc|git-credentials|htpasswd)$|service[-_]?account|\.(keystore|ppk|gpg)$|^(api[-_]?keys?|tokens?|auth)\.(txt|json|ya?ml|cfg|ini|env)$)", re.I)
BACKUP_NAME = re.compile(r"backup", re.I)
BACKUP_OK_EXTENSIONS = {".py", ".md", ".txt", ".ts", ".tsx", ".sql", ".ps1", ".sh", ".cmd"}     # code and documentation ABOUT backups may ship; backup DATA never

ALLOWED_NAMES = {".gitignore", ".env.example", ".gitkeep", ".npmrc", ".editorconfig", "license", "licence"}
ALLOWED_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".mjs", ".css", ".html", ".md", ".txt", ".json", ".sql", ".ini", ".csv", ".svg", ".ico", ".png", ".webmanifest",
                      ".yml", ".yaml", ".toml", ".cfg", ".geojson", ".cmd", ".ps1", ".sh"}
# .geojson is only ever packaged as test data
GEOJSON_ALLOWED_UNDER = ("backend/tests/fixtures/",)

PLACEHOLDER_HINTS = ("paste", "your", "example", "changeme", "placeholder", "xxxx", "<", "random", "token-here", "redacted", "...", "***", "synthetic", "test", "dummy", "fake")
KEY_ASSIGN = re.compile(r"""(?m)^[ \t]*(?:export[ \t]+|set[ \t]+|\$env:)?(?P<name>[A-Z][A-Z0-9_]*(?:MAP_KEY|API_KEY|SECRET|PASSWORD|TOKEN)[A-Z0-9_]*)[ \t]*[=:][ \t]*["']?(?P<val>[^\s"'#`]+)""")
HEX32 = re.compile(r"(?<![0-9A-Za-z])[0-9a-fA-F]{32}(?![0-9A-Za-z])")
VENDOR = [
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github-token", re.compile(r"(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("openai-style-key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("npm-token", re.compile(r"npm_[A-Za-z0-9]{30,}")),
    ("pypi-token", re.compile(r"pypi-[A-Za-z0-9_-]{30,}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
# P3.2a.2: `.npmrc` auth lines and ini/yaml/toml style credentials (lower-case names that KEY_ASSIGN does not see)
NPM_AUTH = re.compile(r"(?im)^[ \t]*(?://[^\s=]+/:)?_(?:authToken|auth|password)[ \t]*=[ \t]*(?P<val>\S+)")
INI_CRED = re.compile(r"""(?im)^[ \t]*(?P<n>password|passwd|secret|token|api[_-]?key|apikey|auth[_-]?token|private[_-]?key)[ \t]*[=:][ \t]*["']?(?P<val>[^\s"'#]{12,})""")
INI_LIKE_EXTENSIONS = {".ini", ".cfg", ".toml", ".yml", ".yaml", ".npmrc", ""}
BEARER = re.compile(r"Bearer[ \t]+[A-Za-z0-9._~+/=-]{20,}")
TEST_PATHS = ("backend/tests/", "frontend/src/test/")          # synthetic literals live here: only the strict rules apply
SECRET_ENV_NAMES = ("FIRMS_MAP_KEY", "INGEST_TOKEN")
MIN_SECRET_LEN = 8


@dataclass(frozen=True)
class Finding:
    path: str
    rule: str
    line: int = 0
    detail: str = ""

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"  {where}  [{self.rule}]" + (f"  {self.detail}" if self.detail else "")


@dataclass
class Plan:
    include: list[str] = field(default_factory=list)
    local_only: list[tuple[str, str]] = field(default_factory=list)
    violations: list[Finding] = field(default_factory=list)


def classify(rel: str, *, strict: bool = False) -> tuple[str, str]:
    """('include'|'local'|'violation', reason). Name rules only; content is scanned separately."""
    name = PurePosixPath(rel).name
    low = name.lower()
    if low in SKIP_FILES:
        return "skip", ""
    # P3.2a.2: the WALK never enters generated / vendored folders, so a working tree may keep them; but an ARCHIVE (verified by name here) must never contain one.
    # Without this rule a ZIP holding frontend/node_modules/x/index.js or backend/.venv/Lib/x.py was accepted because only the extension was looked at.
    for part in PurePosixPath(rel).parts[:-1]:
        if part.lower() in SKIP_DIRS:
            return "violation", f"generated / vendored folder '{part}' must never be packaged"
    for rx, why in LOCAL_ONLY:
        if rx.match(rel):
            return ("violation", f"local runtime file present in the tree (--strict): {why}") if strict else ("local", why)
    if low == ".env.example":
        return "include", ""
    ext = PurePosixPath(low).suffix
    if SENSITIVE_NAME.search(name) or (BACKUP_NAME.search(name) and ext not in BACKUP_OK_EXTENSIONS):
        return "violation", "sensitive-looking file name in an unexpected location"
    if low in ALLOWED_NAMES:
        return "include", ""
    if ext == ".geojson" and not rel.lower().startswith(GEOJSON_ALLOWED_UNDER):
        return "violation", "GeoJSON outside the synthetic test fixtures (boundary data must not be redistributed)"
    if ext in ALLOWED_EXTENSIONS:
        return "include", ""
    return "violation", f"file type '{ext or low}' is not on the allow-list (add it to ALLOWED_EXTENSIONS deliberately if it is meant to ship)"


def _placeholder(value: str) -> bool:
    v = value.lower()
    return len(value) < MIN_SECRET_LEN or v.startswith(("$", "%", "{", "(", "[")) or any(h in v for h in PLACEHOLDER_HINTS)


def _obvious_placeholder(value: str) -> bool:
    v = value.lower()
    return v.startswith(("paste", "your", "changeme")) or v in ("", "none", "null")


def known_secret_values(root: Path, environ=None, use_env_file: bool = True) -> dict[str, str]:
    """name -> value for FIRMS_MAP_KEY / INGEST_TOKEN found in backend/.env or the environment. Used ONLY for comparison; never printed or stored on disk."""
    environ = os.environ if environ is None else environ
    found: dict[str, str] = {}
    env_file = root / "backend" / ".env"
    if use_env_file and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, _, v = s.partition("=")
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k in SECRET_ENV_NAMES and len(v) >= MIN_SECRET_LEN and not _obvious_placeholder(v):
                    found[k] = v
    for k in SECRET_ENV_NAMES:
        v = (environ.get(k) or "").strip()
        if len(v) >= MIN_SECRET_LEN and not _obvious_placeholder(v):
            found.setdefault(k, v)
    return found


def scan_content(rel: str, data: bytes, secrets: dict[str, str]) -> list[Finding]:
    out: list[Finding] = []
    for name, value in secrets.items():
        if value.encode() in data or value.encode() in rel.encode():
            out.append(Finding(rel, "contains-local-secret-value", 0, f"the value of {name} from your local configuration"))
    if b"\x00" in data[:4096]:               # binary (png/ico): only the exact-value check above applies
        return out
    text = data.decode("utf-8-sig", errors="ignore")
    is_test = rel.lower().startswith(TEST_PATHS)
    for i, line in enumerate(text.splitlines(), 1):
        for m in HEX32.finditer(line):
            if len(set(m.group(0).lower())) >= 6:     # 'AAAA...' / '0000...' placeholders have 1-2 distinct characters; a real key has many
                out.append(Finding(rel, "key-shaped-32-hex", i))
        for rule, rx in VENDOR:
            if rx.search(line):
                out.append(Finding(rel, rule, i))
        if not is_test:
            if BEARER.search(line) and not _placeholder(BEARER.search(line).group(0).split(None, 1)[1]):
                out.append(Finding(rel, "bearer-token", i))
            m = KEY_ASSIGN.search(line)
            if m and not _placeholder(m.group("val")):
                out.append(Finding(rel, "secret-assignment", i, f"variable {m.group('name')}"))
            m = NPM_AUTH.search(line)
            if m and not _placeholder(m.group("val")) and not m.group("val").startswith("${"):
                out.append(Finding(rel, "package-registry-credential", i))
            if PurePosixPath(rel.lower()).suffix in INI_LIKE_EXTENSIONS:
                m = INI_CRED.search(line)
                if m and not _placeholder(m.group("val")) and not m.group("val").startswith("${"):
                    out.append(Finding(rel, "secret-assignment", i, f"setting {m.group('n').lower()}"))
    return out


def _fold(rel: str) -> str:
    """Key under which two paths collide on a case-insensitive / normalising file system (Windows, macOS)."""
    return unicodedata.normalize("NFC", rel).casefold()


def _is_link(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def plan_release(root: Path, *, strict: bool = False) -> Plan:
    plan = Plan()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        kept = []
        for d in sorted(dirnames):
            full_dir = Path(dirpath) / d
            if d.lower() in SKIP_DIRS:
                continue
            if _is_link(full_dir):          # os.walk does not follow it AND does not list it as a file: without this check it would vanish silently
                plan.violations.append(Finding(full_dir.relative_to(root).as_posix(), "symlink", 0, "symbolic links / junctions to directories are never packaged"))
                continue
            kept.append(d)
        dirnames[:] = kept
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            rel = full.relative_to(root).as_posix()
            if rel == MANIFEST_NAME:          # generated at build time; a copy left over from an earlier release must not become a duplicate archive entry
                continue
            if _is_link(full):
                plan.violations.append(Finding(rel, "symlink", 0, "symbolic links are never packaged"))
                continue
            kind, why = classify(rel, strict=strict)
            if kind == "skip":
                continue
            if kind == "local":
                plan.local_only.append((rel, why))
            elif kind == "violation":
                plan.violations.append(Finding(rel, "file-policy", 0, why))
            elif full.stat().st_size > MAX_FILE_BYTES:
                plan.violations.append(Finding(rel, "oversized", 0, f"{full.stat().st_size // 1024} KB > {MAX_FILE_BYTES // 1024} KB"))
            else:
                plan.include.append(rel)
    seen: dict[str, str] = {}
    for rel in list(plan.include):             # two paths that differ only by case overwrite each other when extracted on Windows/macOS: refuse, never guess which wins
        key = _fold(rel)
        if key in seen:
            plan.violations.append(Finding(rel, "path-collision", 0, f"differs only by case/normalisation from '{seen[key]}' (they would overwrite each other on Windows/macOS)"))
            plan.include.remove(rel)
        else:
            seen[key] = rel
    return plan


def verify_manifest(z: zipfile.ZipFile, members: dict[str, bytes]) -> list[Finding]:
    """The manifest inside the archive must describe exactly the archive: same paths, same SHA-256. `members` maps relative path -> bytes (manifest excluded)."""
    name = f"{PROJECT_FOLDER}/{MANIFEST_NAME}"
    if name not in z.namelist():
        return [Finding(MANIFEST_NAME, "manifest-missing", 0, "the archive has no RELEASE_MANIFEST.txt")]
    out: list[Finding] = []
    listed: dict[str, str] = {}
    for n, line in enumerate(z.read(name).decode("utf-8", errors="replace").splitlines(), 1):
        if n <= 2 or not line.strip():          # header lines
            continue
        digest, sep, path = line.partition("  ")
        if not sep or not re.fullmatch(r"[0-9a-f]{64}", digest) or not path:
            out.append(Finding(MANIFEST_NAME, "manifest-malformed", n, "expected '<sha256>  <path>'"))
            continue
        if path in listed:
            out.append(Finding(MANIFEST_NAME, "manifest-duplicate-entry", n, path))
        listed[path] = digest
    for path, data in members.items():
        want = listed.get(path)
        if want is None:
            out.append(Finding(path, "manifest-missing-entry", 0, "file is in the archive but not in the manifest"))
        elif hashlib.sha256(data).hexdigest() != want:
            out.append(Finding(path, "manifest-hash-mismatch", 0, "content differs from the SHA-256 recorded in the manifest"))
    for path in listed:
        if path not in members:
            out.append(Finding(path, "manifest-orphan-entry", 0, "listed in the manifest but not in the archive"))
    return out


def audit_zip(zpath: Path, secrets: dict[str, str]) -> list[Finding]:
    """Re-open the finished archive and apply the same rules to what is REALLY inside it, including archive-level integrity:
    duplicate members, names that collide on case-insensitive systems, odd path syntax, and the manifest's hashes."""
    out: list[Finding] = []
    members: dict[str, bytes] = {}
    with zipfile.ZipFile(zpath) as z:
        names: dict[str, str] = {}
        for info in z.infolist():
            if info.is_dir():
                continue
            fname = info.filename
            key = _fold(fname)
            if key in names:
                exact = names[key] == fname
                out.append(Finding(fname, "zip-duplicate-member" if exact else "zip-path-collision", 0,
                                   "the same path appears twice in the archive" if exact else f"differs only by case/normalisation from '{names[key]}'"))
                continue
            names[key] = fname
            parts = PurePosixPath(fname).parts
            if (not parts or parts[0] != PROJECT_FOLDER or ".." in parts or fname.startswith("/") or "\\" in fname or ":" in fname
                    or any(p in ("", ".") for p in fname.split("/")[:-1])):
                out.append(Finding(fname, "zip-path", 0, "unexpected archive path (absolute, parent reference, backslash, drive letter or empty segment)"))
                continue
            rel = "/".join(parts[1:])
            data = z.read(info)
            if rel != MANIFEST_NAME:
                members[rel] = data
                kind, why = classify(rel)
                if kind != "include":
                    out.append(Finding(rel, "zip-file-policy", 0, why or kind))
                    continue
            out.extend(scan_content(rel, data, secrets))
        out.extend(verify_manifest(z, members))
    return out


def build(root: Path, out: Path, *, strict: bool, check_only: bool, environ=None, use_env_file: bool = True, log=print) -> int:
    root = root.resolve()
    if not (root / "backend" / "app").is_dir():
        log(f"not a FireWorks project folder: {root}")
        return 2
    secrets = known_secret_values(root, environ, use_env_file)
    emit = log

    def log(message: str) -> None:        # every line passes through here: a secret VALUE can never be printed, even inside a file name
        for value in secrets.values():
            message = message.replace(value, "<redacted>")
        emit(message)

    out = out.resolve()
    tmp = out.with_name(out.name + ".partial")
    if not check_only and tmp.is_file():
        tmp.unlink()                      # leftover of an earlier run that crashed: it must never be mistaken for a release, and never survive a refusal either
    plan = plan_release(root, strict=strict)
    findings = list(plan.violations)
    for rel in plan.include:
        findings.extend(scan_content(rel, (root / rel).read_bytes(), secrets))

    log(f"project : {root}")
    log(f"checks  : local secret values compared: {', '.join(sorted(secrets)) or 'none found (no backend/.env value and no FIRMS_MAP_KEY / INGEST_TOKEN in the environment)'}")
    log(f"files   : {len(plan.include)} to package, {len(plan.local_only)} local-only left out")
    for rel, why in plan.local_only:
        log(f"  left out  {rel}  ({why})")
    if findings:
        log(f"\nREFUSED: {len(findings)} problem(s). No ZIP was written.")
        for f in findings:
            log(str(f))
        if not check_only and out.exists():
            log(f"note: a file already exists at {out}. It was NOT touched and it comes from an EARLIER run: do not distribute it as if it were this build.")
        return 1
    if check_only:
        log("\nCHECK PASSED (check-only: nothing written).")
        return 0

    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        manifest = []
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in plan.include:
                data = (root / rel).read_bytes()
                manifest.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")
                z.writestr(f"{PROJECT_FOLDER}/{rel}", data)
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            z.writestr(f"{PROJECT_FOLDER}/{MANIFEST_NAME}", f"FireWorks release manifest, built {stamp}\nsha256  path\n" + "\n".join(manifest) + "\n")
        problems = audit_zip(tmp, secrets)
        if problems:
            log(f"\nREFUSED: the finished archive failed its own audit ({len(problems)} problem(s)). No ZIP was kept.")
            for f in problems:
                log(str(f))
            return 1
        os.replace(tmp, out)              # atomic: the final name only ever points at a complete, audited archive
    except OSError as exc:
        log(f"\nI/O ERROR while writing the release ({exc.__class__.__name__}: {exc.strerror or exc}). No ZIP was kept.")
        return 2
    finally:
        if tmp.exists():
            tmp.unlink()
    log(f"\nRELEASE WRITTEN: {out}  ({out.stat().st_size // 1024} KB, {len(plan.include)} files + manifest). Audit of the archive: clean.")
    return 0


def verify_archive(zpath: Path, environ=None, use_env_file: bool = True, root: Path | None = None, log=print) -> int:
    """`--verify`: audit an EXISTING archive with the same rules (names, content, duplicates, case collisions, manifest hashes). Exit 0 clean, 1 problems, 2 unreadable."""
    root = (root or Path(__file__).resolve().parents[2]).resolve()
    secrets = known_secret_values(root, environ, use_env_file)
    emit = log

    def log(message: str) -> None:
        for value in secrets.values():
            message = message.replace(value, "<redacted>")
        emit(message)

    try:
        problems = audit_zip(zpath, secrets)
        count = len(zipfile.ZipFile(zpath).namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        log(f"cannot read {zpath}: {exc.__class__.__name__}")
        return 2
    if problems:
        log(f"VERIFY FAILED: {len(problems)} problem(s) in {zpath}")
        for f in problems:
            log(str(f))
        return 1
    log(f"VERIFY OK: {zpath} ({count} entries): names, content scan, duplicates, case collisions and manifest hashes are clean.")
    return 0


def main(argv=None) -> int:
    default_root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=default_root, help="project folder (default: the folder that contains backend/)")
    ap.add_argument("--out", type=Path, default=None, help="output ZIP (default: <root>/release/FireWorks-<date>.zip)")
    ap.add_argument("--strict", action="store_true", help="fail when local runtime files (.env, *.db, backups ...) exist in the tree, not only when they would be shipped")
    ap.add_argument("--check-only", action="store_true", help="run every check, write nothing")
    ap.add_argument("--verify", type=Path, default=None, metavar="ZIP", help="audit an existing release ZIP (names, content, duplicates, case collisions, manifest hashes) and exit; builds nothing")
    a = ap.parse_args(argv)
    if a.verify is not None:
        return verify_archive(a.verify, root=a.root)
    out = a.out or a.root / "release" / f"FireWorks-{datetime.now(timezone.utc):%Y%m%d}.zip"
    try:
        return build(a.root, out, strict=a.strict, check_only=a.check_only)
    except OSError as exc:
        print(f"I/O error: {exc.__class__.__name__}: {exc.strerror or exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
