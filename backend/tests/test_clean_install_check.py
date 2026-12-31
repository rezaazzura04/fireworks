"""P3.2a.2 clean-install checker (scripts/clean_install_check.py): the logic that can be tested without installing anything: manifest check, pip-freeze comparison, environment neutralisation,
server start / stop, report content, refusal paths. The real run (venv, pip, pytest, npm, uvicorn, vite) is executed on the extracted release and reported separately, per platform.
HERMETIC: temporary directories, local sockets only."""
import hashlib
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts import clean_install_check as cic


def test_pins_are_parsed_and_compared_by_normalised_name():
    c = "# comment\nfastapi==0.162.0\nPyYAML==6.0.3 ; sys_platform != 'win32'\nshapely==2.2.0\nuvicorn[standard]==0.54.0\nzope.interface==7.0\n"
    f = "fastapi==0.162.0\npyyaml==6.0.3\nShapely==2.1.0\ncolorama==0.4.6\nuvicorn==0.54.0\nzope-interface==7.0\n-e git+x#egg=y\n"
    mism, extra, absent = cic.compare_freeze(f, c)
    assert mism == ["shapely: installed 2.1.0, pinned 2.2.0"] and extra == ["colorama"] and absent == []
    mism2, _, absent2 = cic.compare_freeze("fastapi==0.162.0\n", c)
    assert mism2 == [] and "shapely" in absent2


def test_clean_env_neutralises_keys_database_and_scheduler_and_never_leaks_the_parents_values(monkeypatch, tmp_path):
    monkeypatch.setenv("FIRMS_MAP_KEY", "SYNTHETIC-PARENT-KEY-VALUE")
    monkeypatch.setenv("INGEST_TOKEN", "SYNTHETIC-PARENT-TOKEN")
    monkeypatch.setenv("DATABASE_PATH", "/real/production.db")
    monkeypatch.setenv("VIRTUAL_ENV", "/some/venv")
    env = cic.clean_env(tmp_path / "t.db")
    assert env["FIRMS_MAP_KEY"] == "" and env["INGEST_TOKEN"] == "" and env["SCHEDULER_ENABLED"] == "false" and env["DATABASE_PATH"] == str(tmp_path / "t.db")
    assert "VIRTUAL_ENV" not in env and "SYNTHETIC-PARENT" not in " ".join(env.values()) and "/real/production.db" not in env.values()
    assert "DATABASE_PATH" not in cic.clean_env()


def make_tree(tmp_path, files):
    root = tmp_path / "FireWorks"
    lines = ["FireWorks release manifest, test", "sha256  path"]
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")
    (root / "RELEASE_MANIFEST.txt").write_text("\n".join(lines) + "\n")
    return root


def test_manifest_check_passes_on_an_intact_tree_and_names_missing_and_changed_files(tmp_path):
    root = make_tree(tmp_path, {"a.txt": b"A", "backend/b.py": b"B"})
    assert cic.check_manifest(root).status == "PASS"
    (root / "a.txt").write_bytes(b"changed")
    (root / "backend" / "b.py").unlink()
    s = cic.check_manifest(root)
    assert s.status == "FAIL" and "1 missing, 1 changed" in s.detail and "hash differs: a.txt" in s.lines and "missing: backend/b.py" in s.lines
    (root / "RELEASE_MANIFEST.txt").unlink()
    assert cic.check_manifest(root).status == "FAIL"


def test_manifest_check_ignores_generated_folders_that_a_later_step_creates(tmp_path):
    root = make_tree(tmp_path, {"a.txt": b"A"})
    (root / "frontend" / "node_modules" / "x").mkdir(parents=True)
    (root / "frontend" / "node_modules" / "x" / "i.js").write_text("x")
    assert cic.check_manifest(root).status == "PASS"


def test_pytest_summary_line_and_venv_python_path():
    assert cic.pytest_summary(["....", "1009 passed, 7 skipped, 1 warning in 29.9s"]) == "1009 passed, 7 skipped, 1 warning in 29.9s"
    assert cic.pytest_summary(["nothing"]) == ""
    assert str(cic.venv_python(Path("v"))).replace("\\", "/") in ("v/bin/python", "v/Scripts/python.exe")


def test_ansi_colour_codes_are_stripped_before_the_test_summaries_are_read():
    vitest = "\x1b[2m      Tests \x1b[22m \x1b[1m\x1b[32m130 passed\x1b[39m\x1b[22m\x1b[90m (130)\x1b[39m"
    assert cic.strip_ansi(vitest).split() == ["Tests", "130", "passed", "(130)"]
    assert cic.pytest_summary(["\x1b[32m1133 passed\x1b[0m, 7 skipped in 33s"]) == "1133 passed, 7 skipped in 33s"


def test_run_step_reports_pass_fail_timeout_and_a_missing_executable(tmp_path):
    ok = cic.run_step("ok", [sys.executable, "-c", "print('hello')"], tmp_path, os.environ.copy())
    assert (ok.status, ok.lines) == ("PASS", ["hello"])
    bad = cic.run_step("bad", [sys.executable, "-c", "import sys; print('boom', file=sys.stderr); sys.exit(3)"], tmp_path, os.environ.copy())
    assert bad.status == "FAIL" and "exit code 3" in bad.detail and "boom" in bad.lines
    slow = cic.run_step("slow", [sys.executable, "-c", "import time; time.sleep(20)"], tmp_path, os.environ.copy(), timeout=1)
    assert slow.status == "FAIL" and "timed out" in slow.detail
    missing = cic.run_step("none", ["definitely-not-a-program-xyz"], tmp_path, os.environ.copy())
    assert missing.status == "FAIL" and "could not start" in missing.detail


def test_free_port_is_free_and_http_helpers_handle_a_closed_port():
    port = cic.free_port()
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))
    assert cic.http_get(f"http://127.0.0.1:{port}/") == (0, "", "")
    t = time.time()
    assert cic.wait_http(f"http://127.0.0.1:{port}/", 1.2)[0] == 0 and time.time() - t < 6


@pytest.mark.skipif(os.name == "nt", reason="process-group kill is the POSIX branch; the Windows branch (taskkill) is NOT VERIFIED here")
def test_a_started_server_is_reachable_and_stop_tree_kills_it_and_its_child(tmp_path):
    port = cic.free_port()
    script = tmp_path / "srv.py"
    script.write_text(f"import subprocess,sys,time\nsubprocess.Popen([sys.executable,'-m','http.server','{port}','--bind','127.0.0.1'])\ntime.sleep(60)\n")
    proc = cic.start_server([sys.executable, str(script)], tmp_path, os.environ.copy(), tmp_path / "log.txt")
    try:
        assert cic.wait_http(f"http://127.0.0.1:{port}/", 15, proc)[0] == 200
    finally:
        cic.stop_tree(proc)
    time.sleep(0.5)
    assert proc.poll() is not None and cic.http_get(f"http://127.0.0.1:{port}/") == (0, "", "")      # the grandchild is gone too


def test_report_states_platform_failures_and_what_it_cannot_show(tmp_path):
    rep = cic.Report(tmp_path, tmp_path)
    rep.add(cic.Step("a", "PASS", 1.0, "fine"))
    rep.add(cic.Step("b", "FAIL", 2.0, "exit code 1", ["line"] * 30))
    rep.add(cic.Step("c", "SKIP"))
    text = rep.render()
    assert "platform:" in text and "[FAIL] b" in text and "FAILURES PRESENT" in text and text.count("    line") == 25
    assert "browser / WebGL" in text and "live NASA" in text and "only." in text and rep.ok is False
    ok = cic.Report(tmp_path, tmp_path)
    ok.add(cic.Step("a", "PASS"))
    ok.add(cic.Step("s", "SKIP"))
    assert ok.ok and "ALL EXECUTED STEPS PASSED" in ok.render()
    assert cic.Report(tmp_path, tmp_path).ok is False                     # nothing executed is not a pass


def test_main_refuses_to_run_outside_backend_or_with_a_work_dir_inside_the_project(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cic.main(["--work-dir", str(tmp_path / "w")]) == 2
    backend = Path(__file__).resolve().parent.parent
    monkeypatch.chdir(backend)
    assert cic.main(["--work-dir", str(backend.parent / "inside")]) == 2
    assert cic.main(["--work-dir", str(backend / "w")]) == 2
    capsys.readouterr()
    assert not (backend.parent / "inside").exists()


def test_main_never_reads_or_prints_an_env_file(tmp_path, monkeypatch, capsys):
    """Run only the manifest step on a synthetic project that has a decoy backend/.env; the decoy value must not appear anywhere in the output or the report."""
    proj = make_tree(tmp_path, {"backend/constraints.txt": b"x==1\n", "frontend/package.json": b"{}\n"})
    (proj / "backend" / ".env").write_text("FIRMS_MAP_KEY=SYNTHETICDECOYKEY0000000000000000\n")
    monkeypatch.chdir(proj / "backend")
    work = tmp_path / "work"
    assert cic.main(["--work-dir", str(work), "--skip-backend", "--skip-frontend"]) == 0
    out = capsys.readouterr().out + (work / cic.REPORT_NAME).read_text()
    assert "SYNTHETICDECOYKEY" not in out and "env_file_present: True" in out and "never read" in out
