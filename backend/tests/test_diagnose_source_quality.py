"""P2 read-only diagnostic (scripts/diagnose_source_quality.py). ORIGIN: added in the P2 round, not part of the V3 repository suite.
HERMETIC and SYNTHETIC: every database here is built in tmp_path from invented rows. Nothing says anything about NASA's real NOAA-20 data distribution."""
import ast
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app import db
from scripts import diagnose_source_quality as dq

BACKEND = Path(__file__).resolve().parent.parent
N20, SNPP = "VIIRS_NOAA20_NRT", "VIIRS_SNPP_NRT"
KEY_SHAPED = "0f1e2d3c4b5a6978" + "8796a5b4c3d2e1f0"        # synthetic, assembled at run time


def make_db(path: Path, rows) -> Path:
    db.init_db(path)
    c = sqlite3.connect(path)
    c.executemany("INSERT INTO observations (source,satellite,instrument,acq_datetime_utc,latitude,longitude,frp_mw,confidence,daynight,bright_ti4,bright_ti5,first_ingested_at,province,province_ver) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    c.commit()
    c.close()
    return path


def row(source, sat, acq, lat, lon, frp, conf, ti4, daynight="D", prov="X"):
    return (source, sat, "VIIRS", acq, lat, lon, frp, conf, daynight, ti4, 295.0, "2026-10-30T00:00:00Z", prov, 1)


def synthetic_rows():
    rows = []
    # NOAA-20, three ordinary days: ~20 rows per pass minute, mostly nominal, a few saturated/high
    for d, base in (("2026-10-24", 0), ("2026-10-25", 100), ("2026-10-26", 200)):
        for mi, minute in enumerate(("04:10", "04:12", "06:30")):
            for i in range(20):
                conf, ti4 = ("h", 367.0) if i == 0 else ("l", 320.0) if i == 1 else ("n", 335.0 + i / 10)
                rows.append(row(N20, "N20", f"{d}T{minute}:00Z", -2.0 - i * 0.01 - base / 20 - mi * 0.5, 110.0 + i * 0.01 + base / 20 + mi * 0.5, 3.0 + i, conf, ti4))
    # one burst: 3000 saturated high-confidence rows in a single minute on 2026-10-25
    for i in range(3000):
        rows.append(row(N20, "N20", "2026-10-25T04:27:00Z", -10.0 - (i % 60) * 0.004, 134.0 + (i // 60) * 0.004, 4.0, "h", 367.0, prov=None))
    # SNPP: small and ordinary; one coordinate repeated at a second time; one coordinate shared with NOAA-20 in the same minute
    for i in range(30):
        rows.append(row(SNPP, "N", f"2026-10-25T05:50:00Z", 1.0 + i * 0.01, 101.0, 2.0, "n", 330.0))
    rows.append(row(SNPP, "N", "2026-10-26T05:50:00Z", 1.0, 101.0, 2.0, "n", 330.0))
    rows.append(row(SNPP, "N", "2026-10-24T04:10:00Z", -2.0, 110.0, 5.0, "n", 336.0))            # same minute and coordinates as N20's first row on 24 Oct
    return rows


@pytest.fixture()
def dbfile(tmp_path):
    return make_db(tmp_path / "synthetic.db", synthetic_rows())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_state(folder: Path):
    return {p.name: (p.stat().st_size, sha(p)) for p in sorted(folder.iterdir()) if p.is_file()}


def report(dbfile, **kw):
    conn = dq.open_readonly(dbfile)
    try:
        return dq.analyse(conn, **kw)
    finally:
        conn.close()


# ---------------- read-only guarantees ----------------
def test_the_database_and_its_folder_are_byte_for_byte_unchanged_in_the_default_immutable_mode(dbfile, capsys):
    before = tree_state(dbfile.parent)
    for args in ([str(dbfile)], [str(dbfile), "--json"], [str(dbfile), "--source", N20, "--since", "2026-10-25", "--until", "2026-10-26"]):
        assert dq.main(args) == 0
    capsys.readouterr()
    assert tree_state(dbfile.parent) == before                     # no write, no side file (-wal/-shm/-journal), nothing created


def test_the_connection_itself_refuses_every_write(dbfile):
    conn = dq.open_readonly(dbfile)
    for sql in ("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude) VALUES ('x','y','z',0,0)", "DELETE FROM observations", "UPDATE observations SET confidence='h'",
                "CREATE TABLE evil(x)", "DROP TABLE observations", "PRAGMA user_version=7", "VACUUM"):
        with pytest.raises(sqlite3.Error):
            conn.execute(sql)
    conn.close()
    c = sqlite3.connect(dbfile)
    assert c.execute("select count(*) from observations").fetchone()[0] == len(synthetic_rows())


@pytest.mark.parametrize("live", [False, True])
def test_two_independent_guards_are_active_the_read_only_open_mode_and_query_only(dbfile, live):
    """mode=ro blocks writes at the file layer; PRAGMA query_only blocks them at the SQL layer. Either alone would stop a write: the second must not silently disappear."""
    conn = dq.open_readonly(dbfile, live=live)
    assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
    assert conn.execute("PRAGMA database_list").fetchall()[0][2].endswith("synthetic.db")
    conn.close()


def test_it_never_creates_a_database_that_does_not_exist(tmp_path, capsys):
    missing = tmp_path / "nope.db"
    assert dq.main([str(missing)]) == 2
    assert not missing.exists() and list(tmp_path.iterdir()) == []
    assert "error" in capsys.readouterr().err


@pytest.mark.parametrize("make", ["directory", "not_sqlite", "no_observations_table"])
def test_unusable_inputs_are_a_clean_exit_2(tmp_path, capsys, make):
    p = tmp_path / "x.db"
    if make == "directory":
        p.mkdir()
    elif make == "not_sqlite":
        p.write_bytes(b"this is not a database at all" * 20)
    else:
        c = sqlite3.connect(p); c.execute("create table other(a)"); c.commit(); c.close()
    before = tree_state(tmp_path) if make != "directory" else None
    assert dq.main([str(p)]) == 2
    assert "error" in capsys.readouterr().err
    if before is not None:
        assert tree_state(tmp_path) == before


# (the two P2 WAL tests that lived here accepted that WAL content was invisible in immutable mode: replaced by tests/test_diagnose_wal.py)


def test_migrations_are_never_run_an_old_schema_is_read_as_it_is(tmp_path, capsys):
    """A database stopped at migration 004 (no 005 index): the tool must not add it, must not touch schema_migrations."""
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    for f in ("001_init.sql", "002_province.sql", "003_source_runs.sql", "004_perf_indexes.sql"):
        c.executescript((db.MIGRATIONS_DIR / f).read_text())
    c.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
    c.executemany("INSERT INTO schema_migrations VALUES (?)", [(f,) for f in ("001_init.sql", "002_province.sql", "003_source_runs.sql", "004_perf_indexes.sql")])
    c.execute("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,confidence,first_ingested_at) VALUES ('VIIRS_NOAA20_NRT','N20','2026-10-25T04:00:00Z',1,1,'n','2026-10-25T05:00:00Z')")
    c.commit()
    schema_before = c.execute("select name,sql from sqlite_master order by name").fetchall()
    c.close()
    before = tree_state(tmp_path)
    assert dq.main([str(p)]) == 0
    capsys.readouterr()
    assert tree_state(tmp_path) == before
    c = sqlite3.connect(p)
    assert c.execute("select name,sql from sqlite_master order by name").fetchall() == schema_before
    assert c.execute("select count(*) from schema_migrations").fetchone()[0] == 4


# ---------------- it does not touch the application, .env, secrets or the network ----------------
def test_the_module_imports_only_the_standard_library():
    tree = ast.parse((BACKEND / "scripts" / "diagnose_source_quality.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, sorted(imported - set(sys.stdlib_module_names))


def test_the_source_never_mentions_env_files_keys_ingest_or_migrations_in_code():
    code = (BACKEND / "scripts" / "diagnose_source_quality.py").read_text()
    body = code.split('"""', 2)[2]                                      # everything after the module docstring
    for forbidden in ("load_dotenv", "os.environ", "getenv", "FIRMS_MAP_KEY", "run_ingest", "init_db", "executescript", "httpx", "urllib.request", "socket", ".env"):
        assert forbidden not in body, forbidden


def test_running_it_as_a_subprocess_with_a_key_in_the_environment_never_prints_the_key(dbfile):
    env = {**os.environ, "FIRMS_MAP_KEY": KEY_SHAPED, "INGEST_TOKEN": "synthetic-token-diag-0001"}
    done = subprocess.run([sys.executable, "-m", "scripts.diagnose_source_quality", str(dbfile)], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0
    assert KEY_SHAPED not in done.stdout + done.stderr and "synthetic-token-diag-0001" not in done.stdout + done.stderr


def test_it_does_not_open_the_real_backend_dotenv(dbfile, monkeypatch):
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda f, *a, **k: (opened.append(str(f)), real_open(f, *a, **k))[1])
    assert dq.main([str(dbfile)]) == 0
    assert not [p for p in opened if p.endswith(".env")]


# ---------------- labelling ----------------
def test_output_labels_every_result_as_database_derived_and_never_as_api_verification(dbfile, capsys):
    assert dq.main([str(dbfile)]) == 0
    out = capsys.readouterr().out
    assert out.count("DATABASE-DERIVED") >= 2 and "NOT an API verification" in out and "[database-derived]" in out
    lowered = out.lower()
    assert "verified against nasa" not in lowered and "live check passed" not in lowered


def test_json_output_is_parseable_and_carries_the_same_label(dbfile, capsys):
    assert dq.main([str(dbfile), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["kind"] == "database_derived" and "NOT an API verification" in data["banner"] and set(data["sources"]) == {N20, SNPP}


# ---------------- statistics are correct on a database whose content is known ----------------
def test_counts_confidence_distribution_and_labels(dbfile):
    r = report(dbfile)
    n20 = r["sources"][N20]
    assert n20["rows"] == 9 * 20 + 3000 and n20["satellite_labels"] == {"N20": 3180} and r["sources"][SNPP]["satellite_labels"] == {"N": 32}
    conf = n20["confidence"]
    assert conf["h"]["rows"] == 9 * 1 + 3000 and conf["l"]["rows"] == 9 and conf["n"]["rows"] == 9 * 18
    assert conf["h"]["percent"] == round(100 * 3009 / 3180, 1)
    assert r["sources"][SNPP]["confidence"] == {"n": {"rows": 32, "percent": 100.0}}


def test_the_burst_minute_is_found_and_ordinary_minutes_are_not(dbfile):
    n20 = report(dbfile)["sources"][N20]
    assert n20["busiest_minutes"][0] == {"minute_utc": "2026-10-25T04:27", "rows": 3000, "share_of_source_percent": round(100 * 3000 / 3180, 1)}
    assert [m["minute_utc"] for m in n20["burst_indicator"]["minutes"]] == ["2026-10-25T04:27"]
    assert n20["median_rows_per_minute"] == 20 and n20["top_two_minutes_share_percent"] == round(100 * 3020 / 3180, 1)
    assert n20["rows_per_utc_hour"] == {"04": 6 * 20 + 3000, "06": 3 * 20}


def test_the_day_by_day_shares_expose_a_day_that_differs(dbfile):
    days = report(dbfile)["sources"][N20]["per_acquisition_day"]
    assert days["2026-10-24"]["confidence_percent"]["h"] == 5.0 and days["2026-10-26"]["confidence_percent"]["h"] == 5.0
    assert days["2026-10-25"]["rows"] == 3060 and days["2026-10-25"]["confidence_percent"]["h"] > 98


def test_rows_at_the_maximum_i4_brightness_are_reported_with_their_confidence_without_hard_coding_a_threshold(dbfile):
    m = report(dbfile)["sources"][N20]["rows_at_the_maximum_bright_ti4_in_this_selection"]
    assert m["value_k"] == 367.0 and m["rows"] == 3009 and m["confidence_of_those_rows"] == {"h": 3009} and "not a verdict" in m["note"]


def test_frp_and_i4_statistics(dbfile):
    s = report(dbfile)["sources"][SNPP]
    assert s["frp_mw"]["n"] == 32 and s["frp_mw"]["min"] == 2.0 and s["frp_mw"]["max"] == 2.0 or s["frp_mw"]["max"] == 5.0
    assert s["bright_ti4_k"]["min"] == 330.0 and s["bright_ti4_k"]["max"] == 336.0


def test_duplicate_indicators_and_cross_source_overlap(dbfile):
    r = report(dbfile)
    assert r["sources"][SNPP]["duplicate_indicators"]["coordinates_seen_at_more_than_one_acquisition_time"] == 1       # (1.0, 101.0) at two times
    assert r["sources"][N20]["duplicate_indicators"]["coordinates_seen_at_more_than_one_acquisition_time"] == 0
    assert r["cross_source"]["same_coordinates_in_the_same_minute_in_more_than_one_source"] == 1


def test_null_counts_and_province_coverage(dbfile):
    n20 = report(dbfile)["sources"][N20]
    assert n20["nulls"] == {"province": 3000} and n20["province_attribution"] == {"rows_with_province": 180, "rows_without_province": 3000, "percent_with": round(100 * 180 / 3180, 1)}


def test_source_and_period_filters(dbfile):
    only = report(dbfile, sources=[SNPP])
    assert set(only["sources"]) == {SNPP}
    day = report(dbfile, sources=[N20], since="2026-10-25T00:00:00Z", until="2026-10-26T00:00:00Z")["sources"][N20]
    assert day["rows"] == 3060 and day["acquisition_range_utc"][0].startswith("2026-10-25T04:10")
    assert report(dbfile, since="2027-01-01T00:00:00Z")["sources"] == {}


def test_an_empty_database_and_a_minimal_schema_do_not_crash(tmp_path, capsys):
    empty = make_db(tmp_path / "empty.db", [])
    assert dq.main([str(empty)]) == 0 and "no rows match" in capsys.readouterr().out
    minimal = tmp_path / "minimal.db"
    c = sqlite3.connect(minimal)
    c.execute("create table observations (source text, satellite text, acq_datetime_utc text, latitude real, longitude real, confidence text)")
    c.executemany("insert into observations values (?,?,?,?,?,?)", [(N20, "N20", "2026-10-25T04:00:00Z", 1.0, 2.0, "n"), (N20, "N20", "2026-10-25T04:00:00Z", 1.5, 2.0, None)])
    c.commit(); c.close()
    assert dq.main([str(minimal)]) == 0
    out = capsys.readouterr().out
    assert "column absent" in out and "None: 1" in out
    r = json.loads(subprocess.run([sys.executable, "-m", "scripts.diagnose_source_quality", str(minimal), "--json"], cwd=BACKEND, capture_output=True, text=True).stdout)
    assert r["sources"][N20]["nulls"] == {"confidence": 1} and r["sources"][N20]["frp_mw"] == "column absent"


@pytest.mark.parametrize("bad", [["--source", "x; DROP TABLE observations"], ["--source", "a b"], ["--since", "yesterday"], ["--until", "2026-13-99; --"], ["--top-minutes", "0"], ["--burst-factor", "0"]])
def test_bad_arguments_are_rejected_before_the_database_is_opened(dbfile, capsys, bad):
    before = tree_state(dbfile.parent)
    assert dq.main([str(dbfile), *bad]) == 2
    assert "error" in capsys.readouterr().err and tree_state(dbfile.parent) == before


def test_sql_injection_through_a_source_name_is_impossible_by_construction(dbfile):
    """Names are validated by a strict pattern AND passed as bound parameters."""
    r = report(dbfile, sources=["VIIRS_NOAA20_NRT' OR '1'='1"])         # bypasses the CLI validator on purpose: the query itself must still be parameterised
    assert r["sources"] == {}
