"""Clean-install acceptance check for an EXTRACTED FireWorks release (Windows PowerShell, macOS, Linux). P3.2a.2.

    cd <folder where the ZIP was extracted>\\FireWorks\\backend
    python -m scripts.clean_install_check --work-dir $env:TEMP\\fw-clean-check          (PowerShell)
    python -m scripts.clean_install_check --work-dir /tmp/fw-clean-check               (Linux / macOS)

It runs, in order, and writes one plain-text report (`clean_install_report.txt` in the work dir):
  0 manifest   every file listed in RELEASE_MANIFEST.txt exists and has the listed SHA-256 (the extraction is intact)
  1 venv       a NEW virtual environment in the work dir
  2 install    pip install -r requirements-dev.txt -c constraints.txt, then `pip check`, then pip freeze compared with constraints.txt
  3 pytest     the whole backend suite
  4 smoke      python -m scripts.e2e_smoke (synthetic FIRMS, temporary database)
  5 api        starts uvicorn on a free local port with a TEMPORARY database and no key, no scheduler; GET /api/health; stops it
  6 npm        npm ci, npm test, npm run build (frontend/)
  7 vite       starts the Vite dev server on a free port; GET /, /favicon.svg and a transformed module; stops it
What it NEVER does: read or print .env or any key, touch backend/data, use your real database, contact NASA, or ingest. The children run with FIRMS_MAP_KEY and INGEST_TOKEN overridden to empty,
DATABASE_PATH pointing into the work dir and SCHEDULER_ENABLED=false. What it CANNOT show: a browser / WebGL rendering, live NASA ingestion. Each report states the platform it ran on: a Linux result is
not a Windows result. Exit code 0 only if every executed step passed."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPORT_NAME = "clean_install_report.txt"
SENSITIVE_ENV = ("FIRMS_MAP_KEY", "INGEST_TOKEN", "DATABASE_PATH", "SCHEDULER_ENABLED", "VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
GENERATED = {"node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "release", ".git"}


@dataclass
class Step:
    name: str
    status: str = "SKIP"                       # PASS | FAIL | SKIP
    seconds: float = 0.0
    detail: str = ""
    lines: list = field(default_factory=list)


class Report:
    def __init__(self, work: Path, project: Path):
        self.work, self.project, self.steps, self.facts = work, project, [], {}

    def add(self, s: Step) -> Step:
        self.steps.append(s)
        print(f"[{s.status}] {s.name} ({s.seconds:.1f}s) {s.detail}".rstrip(), flush=True)
        return s

    def render(self) -> str:
        out = ["FireWorks clean-install check", f"platform: {platform.platform()} ({platform.machine()})", f"python: {sys.version.split()[0]} ({sys.executable})"]
        out += [f"{k}: {v}" for k, v in sorted(self.facts.items())]
        out.append("")
        for s in self.steps:
            out.append(f"[{s.status}] {s.name}  {s.seconds:.1f}s  {s.detail}")
            if s.status == "FAIL":
                out += ["    " + l for l in s.lines[-25:]]
        ran = [s for s in self.steps if s.status != "SKIP"]
        ok = bool(ran) and all(s.status == "PASS" for s in ran)
        out += ["", f"RESULT: {'ALL EXECUTED STEPS PASSED' if ok else 'FAILURES PRESENT'} on {platform.system()} only.",
                "NOT COVERED BY THIS CHECK: browser / WebGL rendering, live NASA FIRMS ingestion, other operating systems, other Python or Node versions."]
        return "\n".join(out) + "\n"

    @property
    def ok(self) -> bool:
        ran = [s for s in self.steps if s.status != "SKIP"]
        return bool(ran) and all(s.status == "PASS" for s in ran)


def clean_env(db_path: Path | None = None, extra: dict | None = None) -> dict:
    """Environment for children: inherit the machine's, but neutralise everything that could point at real data or a real key."""
    env = {k: v for k, v in os.environ.items() if k not in SENSITIVE_ENV}
    env.update({"FIRMS_MAP_KEY": "", "INGEST_TOKEN": "", "SCHEDULER_ENABLED": "false", "PYTHONDONTWRITEBYTECODE": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "CI": "1"})
    if db_path is not None:
        env["DATABASE_PATH"] = str(db_path)
    env.update(extra or {})
    return env


def run_step(name: str, argv: list, cwd: Path, env: dict, timeout: int = 1800) -> Step:
    t = time.time()
    s = Step(name)
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, errors="replace")
        s.lines = (p.stdout + "\n" + p.stderr).strip().splitlines()
        s.status = "PASS" if p.returncode == 0 else "FAIL"
        s.detail = "" if p.returncode == 0 else f"exit code {p.returncode}"
    except subprocess.TimeoutExpired:
        s.status, s.detail = "FAIL", f"timed out after {timeout}s"
    except OSError as e:
        s.status, s.detail = "FAIL", f"could not start: {type(e).__name__}"
    s.seconds = time.time() - t
    return s


def free_port() -> int:
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        return sk.getsockname()[1]


def stop_tree(proc: subprocess.Popen) -> None:
    """Stop a started server AND its children (npm.cmd starts node as a child on Windows; uvicorn may start workers)."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (OSError, ProcessLookupError):
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def http_get(url: str, timeout: float = 5.0) -> tuple[int, str, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(400_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, "", ""
    except (urllib.error.URLError, OSError, ConnectionError):
        return 0, "", ""


def wait_http(url: str, seconds: float, proc: subprocess.Popen | None = None) -> tuple[int, str, str]:
    end = time.time() + seconds
    last = (0, "", "")
    while time.time() < end:
        last = http_get(url)
        if last[0] == 200:
            return last
        if proc is not None and proc.poll() is not None:
            return last
        time.sleep(0.5)
    return last


def start_server(argv: list, cwd: Path, env: dict, log: Path) -> subprocess.Popen:
    kw: dict = {"cwd": cwd, "env": env, "stdout": open(log, "w", encoding="utf-8"), "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    return subprocess.Popen(argv, **kw)


def check_manifest(project: Path) -> Step:
    t = time.time()
    s = Step("0 manifest: extracted files match RELEASE_MANIFEST.txt")
    man = project / "RELEASE_MANIFEST.txt"
    if not man.exists():
        s.status, s.detail = "FAIL", "RELEASE_MANIFEST.txt not found next to backend/ (run this from <extract>/FireWorks/backend)"
        return s
    listed, bad, missing = {}, [], []
    for n, line in enumerate(man.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if n <= 2 or not line.strip():
            continue
        digest, _, rel = line.partition("  ")
        listed[rel] = digest
    for rel, digest in listed.items():
        p = project / rel
        if not p.is_file():
            missing.append(rel)
        elif hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            bad.append(rel)
    s.lines = [f"missing: {m}" for m in missing[:20]] + [f"hash differs: {b}" for b in bad[:20]]
    s.status = "PASS" if listed and not bad and not missing else "FAIL"
    s.detail = f"{len(listed)} files listed, {len(missing)} missing, {len(bad)} changed"
    s.seconds = time.time() - t
    return s


def norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def parse_pins(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        m = re.match(r"^([A-Za-z0-9_.\-\[\]]+)==([^\s;]+)", line)
        if m:
            out[norm(re.sub(r"\[.*\]", "", m.group(1)))] = m.group(2)
    return out


def compare_freeze(freeze: str, constraints: str) -> tuple[list, list, list]:
    """(version mismatches, installed but not pinned, pinned but not installed). Only the first list is a failure: a platform may legitimately add (colorama) or skip (uvloop) packages."""
    f, c = parse_pins(freeze), parse_pins(constraints)
    mism = [f"{n}: installed {f[n]}, pinned {c[n]}" for n in sorted(f) if n in c and f[n] != c[n]]
    extra = sorted(n for n in f if n not in c)
    absent = sorted(n for n in c if n not in f)
    return mism, extra, absent


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def strip_ansi(text: str) -> str:
    return ANSI.sub("", text)


def pytest_summary(lines: list) -> str:
    for l in reversed([strip_ansi(x) for x in lines]):
        if re.search(r"\b(passed|failed|error)", l):
            return l.strip("= ").strip()
    return ""


def backend_steps(rep: Report, backend: Path, work: Path, skip_tests: bool) -> None:
    venv = work / "venv"
    env = clean_env(work / "pytest-unused.db")
    if venv.exists():
        shutil.rmtree(venv, ignore_errors=True)
    rep.add(run_step("1 venv: create a new virtual environment", [sys.executable, "-m", "venv", str(venv)], backend, env))
    py = str(venv_python(venv))
    if rep.steps[-1].status != "PASS":
        return
    rep.add(run_step("2a install: pip install -r requirements-dev.txt -c constraints.txt", [py, "-m", "pip", "install", "-r", "requirements-dev.txt", "-c", "constraints.txt"], backend, env, 1800))
    if rep.steps[-1].status != "PASS":
        return
    rep.add(run_step("2b pip check", [py, "-m", "pip", "check"], backend, env))
    fr = subprocess.run([py, "-m", "pip", "freeze"], cwd=backend, env=env, capture_output=True, text=True)
    mism, extra, absent = compare_freeze(fr.stdout, (backend / "constraints.txt").read_text(encoding="utf-8"))
    s = Step("2c pip freeze matches constraints.txt (versions)", "PASS" if not mism else "FAIL", 0.0, f"{len(mism)} version mismatches; installed-but-unpinned: {extra or 'none'}; pinned-but-absent: {absent or 'none'}", mism)
    rep.add(s)
    if skip_tests:
        rep.add(Step("3 pytest / 4 smoke", "SKIP", 0, "--skip-tests"))
    else:
        s = run_step("3 pytest: whole backend suite", [py, "-m", "pytest", "-q", "-p", "no:cacheprovider"], backend, env, 3600)
        s.detail = (s.detail + " " + pytest_summary(s.lines)).strip()
        rep.add(s)
        rep.add(run_step("4 smoke: scripts.e2e_smoke (synthetic FIRMS, temporary database)", [py, "-m", "scripts.e2e_smoke"], backend, env, 900))
    # 5 api: temporary database, no key, no scheduler
    port, db = free_port(), work / "clean_install_temp.db"
    if db.exists():
        db.unlink()
    t = time.time()
    s = Step("5 api: uvicorn on a temporary database, GET /api/health")
    proc = start_server([py, "-m", "uvicorn", "app.main:get_app", "--factory", "--host", "127.0.0.1", "--port", str(port)], backend, clean_env(db), work / "uvicorn.log")
    try:
        code, ctype, body = wait_http(f"http://127.0.0.1:{port}/api/health", 40, proc)
        info = {}
        try:
            info = json.loads(body) if code == 200 else {}
        except ValueError:
            pass
        ok = code == 200 and info.get("api", {}).get("status") == "ok" and "database" in info
        s.status, s.detail = ("PASS" if ok else "FAIL"), f"HTTP {code}; database={info.get('database', {}).get('status')}; key_configured={info.get('firms', {}).get('key_configured')}; scheduler_enabled={info.get('scheduler', {}).get('enabled')}"
        if not ok:
            s.lines = (work / "uvicorn.log").read_text(encoding="utf-8", errors="replace").splitlines()
    finally:
        stop_tree(proc)
    s.seconds = time.time() - t
    rep.add(s)


def frontend_steps(rep: Report, frontend: Path, work: Path, skip_tests: bool) -> None:
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        rep.add(Step("6 npm", "FAIL", 0, "node / npm not found on PATH"))
        return
    env = clean_env()
    for tool, cmd in (("node", [node, "--version"]), ("npm", [npm, "--version"])):
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        rep.facts[tool] = r.stdout.strip()
    rep.add(run_step("6a npm ci", [npm, "ci", "--no-audit", "--no-fund"], frontend, env, 1800))
    if rep.steps[-1].status != "PASS":
        return
    if skip_tests:
        rep.add(Step("6b npm test", "SKIP", 0, "--skip-tests"))
    else:
        s = run_step("6b npm test", [npm, "test"], frontend, env, 1800)
        for l in reversed([strip_ansi(x) for x in s.lines]):
            if re.search(r"Tests\s+\d+", l):
                s.detail = (s.detail + " " + " ".join(l.split())).strip()
                break
        rep.add(s)
    s = run_step("6c npm run build", [npm, "run", "build"], frontend, env, 1800)
    idx = frontend / "dist" / "index.html"
    if s.status == "PASS" and not (idx.exists() and "FireWorks" in idx.read_text(encoding="utf-8", errors="replace")):
        s.status, s.detail = "FAIL", "dist/index.html missing or without the FireWorks title"
    rep.add(s)
    port = free_port()
    t = time.time()
    s = Step("7 vite: dev server serves the page, the favicon and a transformed module")
    proc = start_server([npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port), "--strictPort"], frontend, env, work / "vite.log")
    try:
        base = f"http://127.0.0.1:{port}"
        c1, _, html = wait_http(base + "/", 60, proc)
        c2, t2, _ = http_get(base + "/favicon.svg")
        c3, _, js = http_get(base + "/src/main.tsx")
        ok = c1 == 200 and "<title>FireWorks" in html and c2 == 200 and "svg" in t2 and c3 == 200 and "createRoot" in js
        s.status, s.detail = ("PASS" if ok else "FAIL"), f"/ {c1}, /favicon.svg {c2}, /src/main.tsx {c3}"
        if not ok:
            s.lines = (work / "vite.log").read_text(encoding="utf-8", errors="replace").splitlines()
    finally:
        stop_tree(proc)
    s.seconds = time.time() - t
    rep.add(s)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work-dir", type=Path, required=True, help="empty / new folder OUTSIDE the project for the venv, the temporary database, logs and the report")
    ap.add_argument("--skip-backend", action="store_true")
    ap.add_argument("--skip-frontend", action="store_true")
    ap.add_argument("--skip-tests", action="store_true", help="skip the long pytest / smoke / npm test runs (install and start-up checks still run)")
    a = ap.parse_args(argv)
    backend = Path.cwd().resolve()
    project = backend.parent
    if not (backend / "constraints.txt").exists() or not (project / "frontend" / "package.json").exists():
        print("run this from <extracted folder>/FireWorks/backend", file=sys.stderr)
        return 2
    work = a.work_dir.resolve()
    if project in work.parents or work == project:
        print("--work-dir must be OUTSIDE the project folder", file=sys.stderr)
        return 2
    work.mkdir(parents=True, exist_ok=True)
    rep = Report(work, project)
    rep.facts["project"] = project.name
    rep.facts["env_file_present"] = f"{(backend / '.env').exists()} (never read by this check; FIRMS_MAP_KEY and DATABASE_PATH are overridden for every child)"
    rep.add(check_manifest(project))
    if not a.skip_backend:
        backend_steps(rep, backend, work, a.skip_tests)
    if not a.skip_frontend:
        frontend_steps(rep, project / "frontend", work, a.skip_tests)
    text = rep.render()
    (work / REPORT_NAME).write_text(text, encoding="utf-8", newline="\n")
    print("\n" + text)
    print(f"report: {work / REPORT_NAME}")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
