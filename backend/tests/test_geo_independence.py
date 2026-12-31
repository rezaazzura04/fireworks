"""P3.2a isolation guarantees: the geo package and its two scripts are independent of the application, the database, the environment and the network.
Proven three ways: (1) static: the imports of every module; (2) dynamic: a clean subprocess imports and runs everything while a Python AUDIT HOOK records every file open,
socket and sqlite event; (3) hostile surroundings: a decoy .env, database and backup sit next to the work and must stay byte-identical and unread. SYNTHETIC decoys only."""
import ast
import hashlib
import json
import os
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
GEO_FILES = sorted((BACKEND / "geo").glob("*.py"))
SCRIPT_FILES = [BACKEND / "scripts" / "validate_geometry.py", BACKEND / "scripts" / "geo_benchmark.py", BACKEND / "scripts" / "geo_realworld_eval.py", BACKEND / "scripts" / "geo_make_real_cases.py",
                BACKEND / "scripts" / "validate_evidence_points.py"]            # P3.2a.2: stdlib + geo.province_codes only
STDLIB_OK = {"__future__", "ast", "dataclasses", "hashlib", "json", "math", "numbers", "os", "re", "sys", "typing", "unicodedata", "argparse", "pathlib", "importlib", "csv", "datetime", "collections"}
THIRD_OK = {"numpy", "shapely"}
FORBIDDEN = {"app", "fastapi", "starlette", "sqlite3", "httpx", "dotenv", "requests", "urllib", "http", "socket", "uvicorn", "pydantic", "scripts", "tests", "subprocess", "shutil", "tempfile"}


def imported_roots(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    roots = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            roots |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            roots.add("." * n.level + (n.module or "").split(".")[0] if n.level else (n.module or "").split(".")[0])
    return roots


def test_the_package_exists_and_every_module_imports_only_stdlib_numpy_shapely_and_itself():
    assert {p.name for p in GEO_FILES} >= {"__init__.py", "province_codes.py", "geodesy.py", "layers.py", "territory.py", "geometry_validation.py", "benchmark.py", "benchmark_cases.py", "synthetic.py", "evaluation.py", "real_world_sets.py"}
    for p in GEO_FILES:
        roots = {r for r in imported_roots(p) if not r.startswith(".")}
        assert not roots & FORBIDDEN, (p.name, roots & FORBIDDEN)
        assert roots <= STDLIB_OK | THIRD_OK | {"geo"}, (p.name, roots - STDLIB_OK - THIRD_OK)


def test_the_two_scripts_import_only_geo_and_the_standard_library():
    for p in SCRIPT_FILES:
        roots = imported_roots(p)
        assert not roots & (FORBIDDEN - {"scripts"}), (p.name, roots)
        assert roots <= STDLIB_OK | THIRD_OK | {"geo"}, (p.name, roots)


def test_nothing_in_the_application_or_the_older_scripts_uses_the_geo_package():
    users = []
    for p in list((BACKEND / "app").glob("*.py")) + [q for q in (BACKEND / "scripts").glob("*.py") if q not in SCRIPT_FILES]:
        if "geo" in imported_roots(p):
            users.append(p.name)
    assert users == [], "the application behaviour must not depend on P3.2a code: " + ", ".join(users)


def code_without_docstrings(path: Path) -> str:
    """The module's code with docstrings removed (documentation may NAME what is forbidden; code may not USE it)."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
            n.body = n.body[1:] or [ast.Pass()]
    return ast.unparse(tree)


def test_geo_source_contains_no_database_environment_or_network_access():
    for p in GEO_FILES + SCRIPT_FILES:
        code = code_without_docstrings(p)
        for needle in ("os.environ", "getenv", "load_dotenv", "sqlite3", "CREATE TABLE", "INSERT INTO", "UPDATE observations", "DELETE FROM", "urlopen", "requests.", "httpx", ".env\"", "'.env'"):
            assert needle not in code.replace(".env.example", ""), (p.name, needle)


def test_no_geo_module_touches_the_observations_table_or_adds_a_migration():
    assert not [p for p in (BACKEND / "geo").iterdir() if p.suffix in (".sql", ".db", ".sqlite")]
    assert sorted(m.name for m in (BACKEND / "migrations").glob("*.sql")) == ["001_init.sql", "002_province.sql", "003_source_runs.sql", "004_perf_indexes.sql", "005_source_time_index.sql"]


# ---------------------------------------------------------------------------------------------------------------------------------------------
# Dynamic isolation harness (P3.2a.4: rewritten after two real Windows runs, see docs/P3_2A4_WINDOWS_FINDINGS.md).
# A Python AUDIT HOOK is installed in a clean child process BEFORE anything else runs. It RECORDS every file open and every watched event (socket.*, sqlite3.*, subprocess.*, os.system) and BLOCKS every
# watched event by raising PermissionError, so the pipeline cannot reach a network, a database or another process even if it tried. Exceptions, all explicit:
#   1. `socket.gethostname`, on Windows (sys.platform == "win32"), when the IMMEDIATE caller is the function `_node` of the standard library's own platform.py (module name AND file path checked).
#      Every such event is recorded WITH ITS PROVENANCE (the chain of platform.py frames and the first caller outside it). The NUMBER of such events is not constrained: shapely calls
#      platform.system() at import, the harness may call it again, and Windows showed two. Each one must still carry valid provenance.
#      Why it is benign: platform._node() is how the standard library reads the LOCAL machine name on Windows; it opens no connection, resolves no name, sends nothing.
#   2. `socket.__new__` (creating a socket OBJECT, no network access) only inside an explicit window opened by a TEST SCENARIO (ALLOW_SOCKET_CREATION), so that connect / sendto can be provoked
#      with the hook already installed. The pipeline never opens that window; connect, sendto, bind, DNS and every other socket event stay failures at all times.
# The static ban on importing socket / sqlite3 / urllib / http in geo and the scripts is unchanged. A `socket` MODULE in sys.modules is tolerated only after a benign probe on Windows.
# The CHILD ENVIRONMENT is an allowlist: PYTHONPATH, PATH and, on Windows only, SYSTEMROOT (without it Winsock cannot initialise: WinError 10106 when a socket object is created). Nothing else
# of the parent's environment is passed on (no key, token, database path).
# ---------------------------------------------------------------------------------------------------------------------------------------------
HOOK_SOURCE = textwrap.dedent("""
    import json, os, sys
    WATCHED = ("socket.", "sqlite3.", "subprocess.", "os.system")
    FORBIDDEN_MODULE_ROOTS = ("app", "fastapi", "sqlite3", "httpx", "dotenv", "socket", "uvicorn")
    STDLIB_PLATFORM = os.path.normcase(os.path.join(os.path.dirname(os.__file__), "platform.py"))
    BENIGN_CALLER_FUNCTIONS = ("_node",)
    opened, events, benign, setup = [], [], [], []
    ALLOW_SOCKET_CREATION = [False]

    def in_stdlib_platform(frame):
        return frame.f_globals.get("__name__") == "platform" and os.path.normcase(os.path.abspath(frame.f_code.co_filename)) == STDLIB_PLATFORM

    def benign_provenance(event, sys_platform, frame):
        if event != "socket.gethostname" or sys_platform != "win32":
            return None
        if frame is None or not in_stdlib_platform(frame) or frame.f_code.co_name not in BENIGN_CALLER_FUNCTIONS:
            return None
        chain, f = [], frame
        while f is not None and in_stdlib_platform(f):
            chain.append(f.f_code.co_name)
            f = f.f_back
        return {"event": event, "chain": chain, "caller": f.f_globals.get("__name__") if f is not None else None}

    def install(sys_platform):
        def hook(event, args):
            if event == "open" and isinstance(args[0], (str, bytes)) and args[0] not in (None, ""):
                opened.append(os.fsdecode(args[0]) if isinstance(args[0], bytes) else args[0])
            elif event.startswith(WATCHED):
                if event == "socket.__new__" and ALLOW_SOCKET_CREATION[0]:
                    setup.append(event)
                    return
                provenance = benign_provenance(event, sys_platform, sys._getframe(1))
                if provenance is not None:
                    benign.append(provenance)
                    return
                events.append(event)
                raise PermissionError("blocked by the isolation harness: " + event)
        sys.addaudithook(hook)

    def report(sys_platform, **extra):
        mods = sorted(m for m in sys.modules if m.split(".")[0] in FORBIDDEN_MODULE_ROOTS)
        benign_modules = []
        if benign and sys_platform == "win32" and "socket" in mods:
            mods.remove("socket")
            benign_modules.append("socket")
        return {"opened": opened, "events": events, "benign_events": benign, "setup_events": setup, "forbidden_modules_loaded": mods, "benign_modules_loaded": benign_modules, **extra}
""")

EXPECTED_CLASSES = ["IN_PROVINCE", "WATER_UNSPECIFIED", "UNKNOWN", "FOREIGN_LAND"]
ENGINE_BODY = """
    from geo import synthetic, territory, benchmark, province_codes, geometry_validation
    layers = synthetic.layers(l3=True, l4=True)
    params = territory.Parameters(**synthetic.TEST_ONLY_PARAMETERS)
    classes = [c.territory_class for c in territory.classify_batch([(0.5, 110.3), (3.0, 111.0), (0.0, 0.0), (0.2, 112.6)], layers, params)]
    rep = benchmark.evaluate_development([c for c in synthetic.cases() if c.split == "development"], layers, params)
    province_codes.resolve_name("Papua Selatan")
"""
PIPELINE_HEAD = HOOK_SOURCE + textwrap.dedent("""
    install(sys.platform)
""")
PIPELINE = PIPELINE_HEAD + textwrap.dedent(ENGINE_BODY) + textwrap.dedent("""
    print(json.dumps(report(sys.platform, false=rep["false_assignment_case_ids"], classes=classes)))
""")


def child_env(extra=None, *, plat=None, environ=None):
    """The ONLY environment a child process gets: an allowlist (PYTHONPATH, PATH, and on Windows SYSTEMROOT) plus what a test passes explicitly (synthetic decoys). Never the parent's secrets."""
    plat = sys.platform if plat is None else plat
    environ = os.environ if environ is None else environ
    env = {"PYTHONPATH": str(BACKEND), "PATH": environ.get("PATH", "")}
    if plat == "win32":
        root = environ.get("SYSTEMROOT") or environ.get("SystemRoot")
        if not root:
            pytest.fail("SYSTEMROOT is missing from the parent environment on Windows. A child process without it cannot initialise Winsock "
                        "(WinError 10106: the requested service provider could not be loaded or initialized), so no socket scenario can run. Run the tests from a normal PowerShell session.")
        env["SYSTEMROOT"] = root
    env.update(extra or {})
    return env


def run_code(code: str, cwd: Path, env_extra=None) -> dict:
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=cwd, env=child_env(env_extra), timeout=120)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def run_pipeline(cwd: Path, env_extra=None):
    return run_code(PIPELINE, cwd, env_extra)


def P(*parts: str) -> str:
    """Join code fragments written at different indentation levels: each fragment is dedented on its own."""
    return "\n".join(textwrap.dedent(x) for x in parts)


def run_scenario(body: str, sim: str, cwd: Path) -> dict:
    """`body` runs in a clean child with the hook source loaded; it calls install(SIM) FIRST and may set `blocked`. The child reports what the hook saw."""
    code = HOOK_SOURCE + "SIM = " + repr(sim) + "\nblocked = None\n" + textwrap.dedent(body) + "\nprint(json.dumps(report(SIM, blocked=blocked)))\n"
    return run_code(code, cwd)


def secret_open_paths(paths):
    """Paths that a clean pipeline must never open: .env, database / WAL / SHM files, backups. Separators are normalised so the same rule applies on Windows."""
    bad = []
    for path in paths:
        low = path.lower().replace("\\", "/")
        if low.endswith((".env", ".db", ".sqlite", ".sqlite3", "-wal", "-shm")) or "backups" in low.split("/")[:-1] or "fire.db" in low:     # a `backups` FOLDER anywhere in the path, relative or absolute
            bad.append(path)
    return bad


def valid_provenance(e) -> bool:
    """A benign event is valid only with a provenance: it is the hostname event, its immediate caller is platform._node, and the chain is a non-empty list of function names."""
    return (isinstance(e, dict) and e.get("event") == "socket.gethostname" and isinstance(e.get("chain"), list) and e["chain"][:1] == ["_node"]
            and all(isinstance(c, str) for c in e["chain"]) and isinstance(e.get("caller"), (str, type(None))))


def test_a_clean_process_never_imports_the_application_the_database_or_the_network_and_opens_no_secret_file(tmp_path):
    out = run_pipeline(tmp_path)
    assert out["events"] == []                                   # no network, database, subprocess event, except the tolerated Windows probe, which is reported separately WITH provenance
    assert out["setup_events"] == []                             # the pipeline never opens the socket-creation window
    assert out["forbidden_modules_loaded"] == []
    assert out["false"] == [] and out["classes"] == EXPECTED_CLASSES
    assert secret_open_paths(out["opened"]) == []
    if sys.platform != "win32":                                  # the exception exists on Windows only: elsewhere nothing benign may appear
        assert out["benign_events"] == [] and out["benign_modules_loaded"] == []
    else:                                                        # any NUMBER of probes (shapely imports platform at import time), each with valid provenance
        assert all(valid_provenance(e) for e in out["benign_events"]), out["benign_events"]
        assert set(out["benign_modules_loaded"]) <= {"socket"}


def test_decoy_env_database_and_backup_next_to_the_work_stay_unread_and_byte_identical(tmp_path):
    decoys = {tmp_path / ".env": b"FIRMS_MAP_KEY=SYNTHETIC-DECOY-KEY-NOT-REAL\nINGEST_TOKEN=SYNTHETIC-DECOY-TOKEN\n", tmp_path / "fire.db": b"SQLite format 3\x00DECOY",
              tmp_path / "backups" / "fire-backup.db": b"DECOY-BACKUP"}
    (tmp_path / "backups").mkdir()
    for p, data in decoys.items():
        p.write_bytes(data)
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in decoys}
    out = run_pipeline(tmp_path, {"FIRMS_MAP_KEY": "SYNTHETIC-DECOY-ENV-KEY", "INGEST_TOKEN": "SYNTHETIC-DECOY-ENV-TOKEN"})
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in decoys} == before
    assert not [x for x in out["opened"] if Path(x).name in (".env", "fire.db", "fire-backup.db")]
    assert secret_open_paths(out["opened"]) == []
    assert "DECOY" not in json.dumps(out)


# ---------------- the child environment (Windows finding A: no SYSTEMROOT -> WinError 10106 when a socket object is created) ----------------
FAKE_PARENT = {"PATH": r"C:\tools", "SYSTEMROOT": r"C:\Windows", "FIRMS_MAP_KEY": "SYNTHETIC-PARENT-KEY", "INGEST_TOKEN": "SYNTHETIC-PARENT-TOKEN", "DATABASE_PATH": r"D:\real\production.db",
               "HOME": r"C:\Users\x", "USERPROFILE": r"C:\Users\x", "TEMP": r"C:\Temp"}


def test_the_windows_child_environment_is_a_minimal_allowlist_that_includes_systemroot():
    env = child_env(plat="win32", environ=FAKE_PARENT)
    assert set(env) == {"PYTHONPATH", "PATH", "SYSTEMROOT"} and env["SYSTEMROOT"] == r"C:\Windows" and env["PATH"] == r"C:\tools"
    assert "SYNTHETIC-PARENT" not in " ".join(env.values()) and "production.db" not in " ".join(env.values())
    assert child_env(plat="win32", environ={"PATH": "p", "SystemRoot": r"C:\Windows"})["SYSTEMROOT"] == r"C:\Windows"             # either spelling of the variable
    assert set(child_env({"FIRMS_MAP_KEY": "SYNTHETIC-DECOY"}, plat="win32", environ=FAKE_PARENT)) == {"PYTHONPATH", "PATH", "SYSTEMROOT", "FIRMS_MAP_KEY"}   # only what a test passes on purpose


def test_a_windows_parent_without_systemroot_fails_the_test_with_a_clear_diagnostic():
    with pytest.raises(pytest.fail.Exception) as e:
        child_env(plat="win32", environ={"PATH": r"C:\tools"})
    assert "SYSTEMROOT" in str(e.value) and "WinError 10106" in str(e.value) and "Winsock" in str(e.value)


def test_a_non_windows_child_environment_has_no_systemroot_and_no_secrets():
    env = child_env(plat="linux", environ=FAKE_PARENT)
    assert set(env) == {"PYTHONPATH", "PATH"}


def test_the_real_child_environment_carries_systemroot_on_windows_and_never_the_parents_secrets(tmp_path, monkeypatch):
    for k, v in (("FIRMS_MAP_KEY", "SYNTHETIC-PARENT-KEY"), ("INGEST_TOKEN", "SYNTHETIC-PARENT-TOKEN"), ("DATABASE_PATH", "/real/production.db")):
        monkeypatch.setenv(k, v)
    out = run_code("import json, os\nprint(json.dumps({'keys': sorted(k.upper() for k in os.environ), 'systemroot': os.environ.get('SYSTEMROOT'), 'blob': ' '.join(os.environ.values())}))", tmp_path)
    assert "FIRMS_MAP_KEY" not in out["keys"] and "INGEST_TOKEN" not in out["keys"] and "DATABASE_PATH" not in out["keys"] and "SYNTHETIC-PARENT" not in out["blob"]
    if sys.platform == "win32":
        assert out["systemroot"] and out["systemroot"].lower() == os.environ["SYSTEMROOT"].lower()
    else:
        assert out["systemroot"] is None


# ---------------- the one tolerated Windows probe, with provenance ----------------
PLATFORM_PROBE = """
    import platform
    exec(compile("def _node(default=''):\\n    import socket\\n    return socket.gethostname()\\ndef _fw_system():\\n    return _node()\\ndef _fw_probe():\\n    import socket\\n    return socket.gethostname()\\n", platform.__file__, "exec"), platform.__dict__)
"""


def test_the_windows_platform_hostname_probe_is_benign_and_carries_its_provenance(tmp_path):
    """Simulates the exact Windows chain (stdlib platform.py: system -> _node -> socket.gethostname) with the win32 rule."""
    out = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        try:
            platform._fw_system()
        except Exception as e:
            blocked = type(e).__name__
    """), "win32", tmp_path)
    assert out["events"] == [] and out["blocked"] is None
    assert out["benign_events"] == [{"event": "socket.gethostname", "chain": ["_node", "_fw_system"], "caller": "__main__"}]
    assert out["forbidden_modules_loaded"] == [] and out["benign_modules_loaded"] == ["socket"]


def test_any_number_of_valid_hostname_probes_is_accepted_but_each_needs_provenance(tmp_path):
    """Windows showed TWO events (shapely calls platform.system() at import, the harness may call it again): the count must not matter, the provenance of every event must."""
    out = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        for _ in range(3):
            platform._fw_system()
        platform._node()
    """, ENGINE_BODY), "win32", tmp_path)
    assert out["events"] == [] and len(out["benign_events"]) >= 4 and all(valid_provenance(e) for e in out["benign_events"])
    one = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        platform._node()
    """), "win32", tmp_path)
    assert len(one["benign_events"]) == 1 and valid_provenance(one["benign_events"][0])


def test_the_real_platform_calls_are_silent_or_benign_with_provenance_on_every_os(tmp_path):
    out = run_scenario("""
        import platform
        install(SIM)
        platform.system(); platform.node()                      # the calls shapely and the standard library make; platform.platform() / processor may spawn `uname` and are not part of the pipeline
    """, "win32", tmp_path)
    assert out["events"] == [] and out["blocked"] is None
    assert all(valid_provenance(e) for e in out["benign_events"])
    if sys.platform != "win32":
        assert out["benign_events"] == []


@pytest.mark.parametrize("sim", ["linux", "darwin", "cygwin"])
def test_the_same_probe_is_NOT_benign_on_any_other_platform(tmp_path, sim):
    out = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        try:
            platform._fw_system()
        except Exception as e:
            blocked = type(e).__name__
    """), sim, tmp_path)
    assert out["events"] == ["socket.gethostname"] and out["benign_events"] == [] and out["blocked"] == "PermissionError"
    assert out["forbidden_modules_loaded"] == ["socket"] and out["benign_modules_loaded"] == []


def test_a_hostname_event_from_a_platform_function_other_than_node_is_not_accepted(tmp_path):
    """Not a broad allowlist by module: the immediate caller must be platform._node, not just 'something inside platform.py'."""
    out = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        try:
            platform._fw_probe()
        except Exception as e:
            blocked = type(e).__name__
    """), "win32", tmp_path)
    assert out["events"] == ["socket.gethostname"] and out["benign_events"] == [] and out["blocked"] == "PermissionError"


def test_gethostname_from_any_other_caller_is_still_a_failure_even_on_windows(tmp_path):
    out = run_scenario("""
        import socket
        install(SIM)
        try:
            socket.gethostname()
        except Exception as e:
            blocked = type(e).__name__
    """, "win32", tmp_path)
    assert out["events"] == ["socket.gethostname"] and out["benign_events"] == [] and out["blocked"] == "PermissionError" and out["forbidden_modules_loaded"] == ["socket"]


def test_a_user_function_that_merely_sits_under_platform_is_not_trusted(tmp_path):
    out = run_scenario("""
        import platform, socket
        def _node(default=""):
            return socket.gethostname()
        platform.node = _node
        install(SIM)
        try:
            platform.node()
        except Exception as e:
            blocked = type(e).__name__
    """, "win32", tmp_path)
    assert out["events"] == ["socket.gethostname"] and out["benign_events"] == [] and out["blocked"] == "PermissionError"


def test_a_file_that_merely_calls_itself_platform_is_not_the_standard_library(tmp_path):
    out = run_scenario("""
        import platform, os
        fake = {"__name__": "platform"}
        exec(compile("def _node(default=''):\\n    import socket\\n    return socket.gethostname()\\n", os.path.join("elsewhere", "platform.py"), "exec"), fake)
        install(SIM)
        try:
            fake["_node"]()
        except Exception as e:
            blocked = type(e).__name__
    """, "win32", tmp_path)
    assert out["events"] == ["socket.gethostname"] and out["benign_events"] == [] and out["blocked"] == "PermissionError"


def test_every_other_name_lookup_event_stays_a_failure_even_from_platform_node(tmp_path):
    for call in ("socket.gethostbyname('example.invalid')", "socket.getfqdn()", "socket.gethostbyaddr('127.0.0.1')", "socket.getaddrinfo('example.invalid', 80)"):
        out = run_scenario(f"""
            import platform
            exec(compile("def _node(default=''):\\n    import socket\\n    return {call}\\n", platform.__file__, "exec"), platform.__dict__)
            install(SIM)
            try:
                platform._node()
            except Exception as e:
                blocked = type(e).__name__
        """, "win32", tmp_path)
        assert out["events"] and out["benign_events"] == [] and out["blocked"] == "PermissionError", call


# ---------------- socket scenarios: the hook is installed FIRST; no network is ever reached ----------------
SOCKET_WINDOW = """
    install(SIM)
    import socket
    ALLOW_SOCKET_CREATION[0] = True
    {create}
    ALLOW_SOCKET_CREATION[0] = False
"""


@pytest.fixture()
def tcp_listener():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    s.settimeout(0.6)
    yield s
    s.close()


@pytest.fixture()
def udp_listener():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(0.6)
    yield s
    s.close()


@pytest.mark.parametrize("sim", ["win32", "linux"])
def test_connect_is_blocked_by_the_hook_and_nothing_reaches_a_real_listener(tmp_path, tcp_listener, sim):
    port = tcp_listener.getsockname()[1]
    out = run_scenario(P(SOCKET_WINDOW.format(create="s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)"), f"""
try:
    s.connect(("127.0.0.1", {port}))
except Exception as e:
    blocked = type(e).__name__
"""), sim, tmp_path)
    assert out["events"] == ["socket.connect"] and out["blocked"] == "PermissionError" and out["benign_events"] == [] and out["setup_events"] == ["socket.__new__"]
    with pytest.raises((socket.timeout, BlockingIOError)):
        tcp_listener.accept()                                   # no connection ever arrived: blocked by the hook, not by luck of the OS


@pytest.mark.parametrize("sim", ["win32", "linux"])
def test_sendto_is_blocked_by_the_hook_and_nothing_reaches_a_real_listener(tmp_path, udp_listener, sim):
    port = udp_listener.getsockname()[1]
    out = run_scenario(P(SOCKET_WINDOW.format(create="u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)"), f"""
try:
    u.sendto(b"x", ("127.0.0.1", {port}))
except Exception as e:
    blocked = type(e).__name__
"""), sim, tmp_path)
    assert out["events"] == ["socket.sendto"] and out["blocked"] == "PermissionError" and out["benign_events"] == []
    with pytest.raises((socket.timeout, BlockingIOError)):
        udp_listener.recvfrom(16)                               # no datagram ever arrived


@pytest.mark.parametrize("action, event", [
    ('socket.getaddrinfo("example.invalid", 80)', "socket.getaddrinfo"),
    ('socket.gethostbyname("example.invalid")', "socket.gethostbyname"),
    ('socket.create_connection(("127.0.0.1", 9), timeout=1)', "socket."),
    ('socket.socket(socket.AF_INET, socket.SOCK_STREAM)', "socket.__new__"),
])
@pytest.mark.parametrize("sim", ["win32", "linux"])
def test_dns_connection_helpers_and_socket_creation_are_failures_and_blocked(tmp_path, action, event, sim):
    out = run_scenario(f"install(SIM)\nimport socket\ntry:\n    {action}\nexcept Exception as e:\n    blocked = type(e).__name__\n", sim, tmp_path)
    assert any(e.startswith(event) for e in out["events"]), out["events"]
    assert out["blocked"] == "PermissionError" and out["benign_events"] == [] and out["setup_events"] == []


def test_the_socket_creation_window_closes_again_and_is_never_opened_by_the_pipeline(tmp_path):
    out = run_scenario(P(SOCKET_WINDOW.format(create="s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)"), """
try:
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
except Exception as e:
    blocked = type(e).__name__
"""), "win32", tmp_path)
    assert out["setup_events"] == ["socket.__new__"] and out["events"] == ["socket.__new__"] and out["blocked"] == "PermissionError"
    assert run_pipeline(tmp_path)["setup_events"] == []


def test_inside_the_creation_window_only_creating_the_socket_object_is_allowed(tmp_path, tcp_listener):
    """The window exists so a scenario can obtain a socket object with the hook already installed. connect, sendto and DNS stay failures INSIDE the window too."""
    port = tcp_listener.getsockname()[1]
    out = run_scenario(f"""
install(SIM)
import socket
ALLOW_SOCKET_CREATION[0] = True
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
results = []
for label, call in (("connect", lambda: s.connect(("127.0.0.1", {port}))), ("sendto", lambda: s.sendto(b"x", ("127.0.0.1", {port}))), ("dns", lambda: socket.getaddrinfo("example.invalid", 80))):
    try:
        call()
        results.append([label, "ALLOWED"])
    except Exception as e:
        results.append([label, type(e).__name__])
ALLOW_SOCKET_CREATION[0] = False
blocked = results
""", "win32", tmp_path)
    assert out["blocked"] == [["connect", "PermissionError"], ["sendto", "PermissionError"], ["dns", "PermissionError"]]
    assert out["events"] == ["socket.connect", "socket.sendto", "socket.getaddrinfo"] and out["setup_events"] == ["socket.__new__"]
    with pytest.raises((socket.timeout, BlockingIOError)):
        tcp_listener.accept()


def test_the_real_pipeline_head_blocks_socket_creation_because_it_never_opens_the_window(tmp_path):
    out = run_code(PIPELINE_HEAD + textwrap.dedent(ENGINE_BODY) + textwrap.dedent("""
        import socket
        blocked = None
        try:
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        except Exception as e:
            blocked = type(e).__name__
        print(json.dumps(report(sys.platform, blocked=blocked)))
    """), tmp_path)
    assert out["blocked"] == "PermissionError" and "socket.__new__" in out["events"] and out["setup_events"] == []


def test_the_provenance_validator_rejects_everything_that_is_not_a_valid_benign_event():
    good = {"event": "socket.gethostname", "chain": ["_node", "system"], "caller": "shapely"}
    assert valid_provenance(good) and valid_provenance({**good, "caller": None})
    for bad in ({}, None, "socket.gethostname", {**good, "event": "socket.connect"}, {**good, "chain": []}, {**good, "chain": ["system", "_node"]}, {**good, "chain": ["_node", 3]},
                {**good, "chain": "_node"}, {**good, "caller": 5}, {"event": "socket.gethostname"}):
        assert not valid_provenance(bad), bad


def test_a_benign_hostname_probe_does_not_open_the_door_to_a_later_connection(tmp_path, tcp_listener):
    port = tcp_listener.getsockname()[1]
    out = run_scenario(P(PLATFORM_PROBE, SOCKET_WINDOW.format(create="s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)"), f"""
platform._fw_system()
try:
    s.connect(("127.0.0.1", {port}))
except Exception as e:
    blocked = type(e).__name__
"""), "win32", tmp_path)
    assert len(out["benign_events"]) == 1 and valid_provenance(out["benign_events"][0]) and out["events"] == ["socket.connect"] and out["blocked"] == "PermissionError"
    with pytest.raises((socket.timeout, BlockingIOError)):
        tcp_listener.accept()


def test_database_and_subprocess_access_stay_failures_and_are_blocked(tmp_path):
    db = run_scenario("""
        import sqlite3
        install(SIM)
        try:
            sqlite3.connect(":memory:")
        except Exception as e:
            blocked = type(e).__name__
    """, "win32", tmp_path)
    assert any(e.startswith("sqlite3.") for e in db["events"]) and db["blocked"] == "PermissionError"
    sp = run_scenario("""
        import subprocess
        install(SIM)
        try:
            subprocess.run(["definitely-not-a-program"])
        except Exception as e:
            blocked = type(e).__name__
    """, "win32", tmp_path)
    assert any(e.startswith("subprocess.") for e in sp["events"]) and sp["blocked"] == "PermissionError"


def test_opening_an_env_file_or_a_decoy_database_is_still_detected(tmp_path):
    (tmp_path / "backups").mkdir()
    for name in (".env", "fire.db", "fire.db-wal", "backups/x.dat"):
        (tmp_path / name).write_bytes(b"DECOY")
    out = run_scenario("""
        install(SIM)
        for name in (".env", "fire.db", "fire.db-wal", "backups/x.dat"):
            open(name, "rb").close()
    """, "linux", tmp_path)
    bad = secret_open_paths(out["opened"])
    assert len(bad) == 4 and any(b.endswith(".env") for b in bad) and any(b.endswith("fire.db") for b in bad)
    assert secret_open_paths([r"C:\proj\backups\x.txt", r"C:\proj\data\fire.db-shm", r"C:\proj\.env"]) == [r"C:\proj\backups\x.txt", r"C:\proj\data\fire.db-shm", r"C:\proj\.env"]
    assert secret_open_paths(["/ok/readme.md", r"C:\ok\readme.md"]) == []


def test_the_benign_exception_is_exactly_one_event_on_one_platform_from_one_function_of_one_file():
    """Truth table of `benign_provenance` (the hook source is executed in-process WITHOUT installing the hook)."""
    import platform
    ns: dict = {}
    exec(HOOK_SOURCE, ns)
    probe_src = "import sys\ndef {name}():\n    return sys._getframe()\n"
    exec(compile(probe_src.format(name="_node"), platform.__file__, "exec"), platform.__dict__)
    exec(compile(probe_src.format(name="_other"), platform.__file__, "exec"), platform.__dict__)
    from_node = platform._node()
    from_other = platform._other()
    from_here = sys._getframe()
    fake: dict = {"__name__": "platform"}
    exec(compile(probe_src.format(name="_node"), "elsewhere/platform.py", "exec"), fake)
    from_fake = fake["_node"]()
    f = ns["benign_provenance"]
    ok = f("socket.gethostname", "win32", from_node)
    assert ok is not None and ok["chain"][0] == "_node" and ok["event"] == "socket.gethostname"
    assert f("socket.gethostname", "linux", from_node) is None and f("socket.gethostname", "darwin", from_node) is None
    assert f("socket.gethostname", "win32", from_other) is None and f("socket.gethostname", "win32", from_here) is None and f("socket.gethostname", "win32", from_fake) is None
    assert f("socket.gethostname", "win32", None) is None
    for event in ("socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.__new__", "socket.bind", "sqlite3.connect", "subprocess.Popen"):
        assert f(event, "win32", from_node) is None, event


def test_the_static_ban_on_importing_network_database_modules_is_unchanged(tmp_path):
    assert {"socket", "sqlite3", "urllib", "http", "httpx", "requests", "subprocess", "app", "dotenv"} <= FORBIDDEN
    probe = tmp_path / "probe.py"
    for line in ("import socket", "from socket import gethostname", "import sqlite3", "from urllib import request", "import http.client"):
        probe.write_text(line + "\n", encoding="utf-8")
        assert imported_roots(probe) & FORBIDDEN, line


def test_the_pipeline_outputs_do_not_change_when_valid_probes_happen_first(tmp_path):
    """No false geographic assignment, and the classification is identical with and without the Windows probe (whatever the number of probe events)."""
    with_probe = run_scenario(P(PLATFORM_PROBE, """
        install(SIM)
        platform._fw_system()
    """, ENGINE_BODY, """
        blocked = {"classes": classes, "false": rep["false_assignment_case_ids"]}
    """), "win32", tmp_path)
    without = run_scenario(P("""
        install(SIM)
    """, ENGINE_BODY, """
        blocked = {"classes": classes, "false": rep["false_assignment_case_ids"]}
    """), "linux", tmp_path)
    assert with_probe["blocked"] == without["blocked"] == {"classes": EXPECTED_CLASSES, "false": []}
    assert with_probe["events"] == [] and len(with_probe["benign_events"]) >= 1 and all(valid_provenance(e) for e in with_probe["benign_events"])


def test_the_engine_cannot_use_a_socket_even_if_it_tried(tmp_path):
    out = run_scenario(P("""
        install(SIM)
    """, ENGINE_BODY, """
        import socket
        try:
            socket.create_connection(("127.0.0.1", 9), timeout=1)
        except Exception as e:
            blocked = type(e).__name__
    """), "win32", tmp_path)
    assert out["blocked"] == "PermissionError" and any(e.startswith("socket.") for e in out["events"]) and out["setup_events"] == []


def test_reports_and_results_never_echo_environment_values(tmp_path, monkeypatch):
    monkeypatch.setenv("FIRMS_MAP_KEY", "SYNTHETIC-DECOY-ENV-KEY")
    from geo import benchmark, synthetic, territory
    p = territory.Parameters(**synthetic.TEST_ONLY_PARAMETERS)
    rep = benchmark.evaluate_development([c for c in synthetic.cases() if c.split == "development"], synthetic.layers(), p)
    assert "DECOY" not in json.dumps(rep, default=str)


def test_the_release_builder_still_refuses_what_it_refused_before_and_accepts_the_new_files():
    sys.path.insert(0, str(BACKEND))
    from scripts import make_release
    for rel in ("backend/geo/territory.py", "backend/geo/benchmark_cases.py", "backend/scripts/validate_geometry.py", "backend/tests/test_geo_territory.py", "docs/PROVINCE_CODE_MAPPING.md"):
        assert make_release.classify(rel)[0] == "include", rel
    for rel in ("backend/data/boundaries/indonesia-38-provinces.geojson", "backend/data/boundaries/ne_10m.json", "backend/geo/provinces.geojson", "backend/geo/fire.db", "backend/.env"):
        assert make_release.classify(rel)[0] in ("local", "violation"), rel
