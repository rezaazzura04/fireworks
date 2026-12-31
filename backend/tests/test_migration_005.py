"""Migration 005: composite index (source, acq_datetime_utc) for the per-product freshness lookup of GET /api/health.
Synthetic data. Query PLANS are asserted (they prove the index is relevant); no speed-up is claimed here (see the measurement in the Batch 1 report)."""
import re
import sqlite3
from pathlib import Path

from app import db
from app.main import create_app
from tests.conftest import mk_settings

HEALTH_SQL = "SELECT MAX(acq_datetime_utc) m FROM observations WHERE source=?"
PREVIOUS = ("001_init.sql", "002_province.sql", "003_source_runs.sql", "004_perf_indexes.sql")


def plan(path, sql, args=()):
    c = sqlite3.connect(path)
    try:
        return " | ".join(r[-1] for r in c.execute("EXPLAIN QUERY PLAN " + sql, args))
    finally:
        c.close()


def previous_schema_db(path):
    """A database exactly as the previous release left it: migrations 001-004 applied and recorded, with data in it."""
    c = sqlite3.connect(path)
    for f in PREVIOUS:
        c.executescript((db.MIGRATIONS_DIR / f).read_text())
    c.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
    c.executemany("INSERT INTO schema_migrations VALUES (?)", [(f,) for f in PREVIOUS])
    rows = [("VIIRS_NOAA20_NRT", "N20", f"2026-10-{d:02d}T01:00:00Z", -1.0, 101.0 + d / 100, 9.5 + d, "h", "x") for d in range(1, 11)]
    rows += [("VIIRS_SNPP_NRT", "N", "2026-10-05T02:00:00Z", -2.0, 102.0, 3.25, "n", "x")]
    c.executemany("INSERT INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at) VALUES (?,?,?,?,?,?,?,?)", rows)
    c.commit()
    before = c.execute("SELECT * FROM observations ORDER BY id").fetchall()
    c.close()
    return before


def test_the_next_migration_number_follows_the_existing_sequence():
    names = sorted(p.name for p in db.MIGRATIONS_DIR.glob("*.sql"))
    assert names[:4] == list(PREVIOUS) and names[4] == "005_source_time_index.sql" and len(names) == 5


def test_applied_to_a_database_at_the_previous_schema_it_adds_the_index_and_changes_no_data(tmp_path):
    s = mk_settings(tmp_path)
    before = previous_schema_db(s.db_file)
    assert "idx_obs_source_time" not in {r[1] for r in sqlite3.connect(s.db_file).execute("PRAGMA index_list(observations)")}
    create_app(s)                                                                           # the normal migration mechanism
    c = sqlite3.connect(s.db_file)
    assert [r[2] for r in c.execute("PRAGMA index_info(idx_obs_source_time)").fetchall()] == ["source", "acq_datetime_utc"]
    assert c.execute("SELECT * FROM observations ORDER BY id").fetchall() == before          # every row and value identical
    assert "005_source_time_index.sql" in {r[0] for r in c.execute("SELECT name FROM schema_migrations")}


def test_it_is_idempotent_on_restart_and_when_the_sql_is_run_again_by_hand(tmp_path):
    s = mk_settings(tmp_path)
    previous_schema_db(s.db_file)
    for _ in range(3):
        create_app(s)                                                                       # second and third start: a no-op
    c = sqlite3.connect(s.db_file)
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE name='005_source_time_index.sql'").fetchone()[0] == 1
    c.executescript((db.MIGRATIONS_DIR / "005_source_time_index.sql").read_text())         # even re-running the file itself must not fail
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='idx_obs_source_time'").fetchone()[0] == 1


def test_a_fresh_database_gets_every_migration_including_005(tmp_path):
    s = mk_settings(tmp_path)
    create_app(s)
    c = sqlite3.connect(s.db_file)
    assert {r[0] for r in c.execute("SELECT name FROM schema_migrations")} >= {"005_source_time_index.sql", *PREVIOUS}
    assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='idx_obs_source_time'").fetchone()[0] == 1


def test_the_health_query_in_main_py_is_exactly_the_one_this_index_is_for():
    src = (Path(__file__).resolve().parent.parent / "app" / "main.py").read_text()
    assert 'SELECT MAX(acq_datetime_utc) m FROM observations WHERE source=?' in src


def test_the_query_plan_uses_the_new_index_after_migration_and_not_before(tmp_path):
    s = mk_settings(tmp_path)
    previous_schema_db(s.db_file)
    old = plan(s.db_file, HEALTH_SQL, ("VIIRS_NOAA20_NRT",))
    assert "idx_obs_source_time" not in old and "sqlite_autoindex_observations_1" in old     # before: walks the whole source in the UNIQUE index
    create_app(s)
    new = plan(s.db_file, HEALTH_SQL, ("VIIRS_NOAA20_NRT",))
    assert "COVERING INDEX idx_obs_source_time" in new and "(source=?)" in new


def test_the_query_returns_the_same_answer_before_and_after(tmp_path):
    s = mk_settings(tmp_path)
    previous_schema_db(s.db_file)
    ask = lambda src: sqlite3.connect(s.db_file).execute("SELECT MAX(acq_datetime_utc) FROM observations WHERE source=?", (src,)).fetchone()[0]
    old = (ask("VIIRS_NOAA20_NRT"), ask("VIIRS_SNPP_NRT"), ask("VIIRS_NOAA21_NRT"))
    create_app(s)
    assert (ask("VIIRS_NOAA20_NRT"), ask("VIIRS_SNPP_NRT"), ask("VIIRS_NOAA21_NRT")) == old == ("2026-10-10T01:00:00Z", "2026-10-05T02:00:00Z", None)
