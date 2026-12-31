import threading
from dataclasses import replace

import httpx
from fastapi.testclient import TestClient

from app import db, ingest as ingest_mod
from app.firms_client import FirmsClient
from app.main import create_app
from tests.conftest import make_client_factory


def blocking_client(csv_text):
    gate, release = threading.Event(), threading.Event()

    def handler(req):
        gate.set()
        release.wait(10)
        return httpx.Response(200, text=csv_text)

    return FirmsClient("TESTKEY_SYNTHETIC_0000", "https://example.test/api/area/csv", transport=httpx.MockTransport(handler)), gate, release


def test_reads_work_while_ingest_runs_and_second_run_gets_409(settings, csv_text):
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    cl, gate, release = blocking_client(csv_text)
    out, conn = [], db.connect(settings.db_file)
    t = threading.Thread(target=lambda: out.append(ingest_mod.run_ingest(conn, cl, settings)))
    t.start()
    assert gate.wait(5)
    try:
        assert c.get("/api/health").json()["firms"]["ingest_running"] is True
        assert c.get("/api/observations").json()["total"] == 0
        assert c.post("/api/ingest").status_code == 409  # in-process lock
    finally:
        release.set()
        t.join(10)
    assert out[0]["rows_inserted"] == 3
    assert c.get("/api/observations").json()["total"] == 3
    assert c.get("/api/health").json()["firms"]["ingest_running"] is False


def test_db_level_guard_blocks_second_worker(settings, csv_text, monkeypatch):
    create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text)))
    cl, gate, release = blocking_client(csv_text)
    conn1, conn2 = db.connect(settings.db_file), db.connect(settings.db_file)
    t = threading.Thread(target=lambda: ingest_mod.run_ingest(conn1, cl, settings))
    t.start()
    assert gate.wait(5)
    try:
        monkeypatch.setattr(ingest_mod, "_lock", threading.Lock())  # simulate a different process: fresh in-process lock
        try:
            ingest_mod.run_ingest(conn2, cl, settings)
            raised = False
        except ingest_mod.IngestBusy:
            raised = True
        assert raised
    finally:
        release.set()
        t.join(10)


def test_stale_running_row_expires_after_ttl(settings, csv_text):
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    conn = db.connect(settings.db_file)
    conn.execute("INSERT INTO ingestion_runs (started_at,status,trigger,sources) VALUES ('2020-01-01T00:00:00Z','running','manual','x')")
    assert c.post("/api/ingest").status_code == 200  # old crashed run no longer blocks
    row = conn.execute("SELECT status,error FROM ingestion_runs WHERE started_at='2020-01-01T00:00:00Z'").fetchone()
    assert row["status"] == "failed" and "interrupted" in row["error"]
    conn.execute("INSERT INTO ingestion_runs (started_at,status,trigger,sources) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ','now'),'running','manual','x')")
    assert c.post("/api/ingest").status_code == 409  # fresh running row does block


def test_readers_not_blocked_by_open_writer_and_see_only_committed_data(settings, csv_text):
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    c.post("/api/ingest")
    w = db.connect(settings.db_file)
    w.execute("BEGIN IMMEDIATE")
    w.execute("DELETE FROM observations")  # uncommitted
    assert c.get("/api/observations").json()["total"] == 3
    assert c.get("/api/health").json()["database"]["observation_count"] == 3
    w.execute("ROLLBACK")
    assert c.get("/api/observations").json()["total"] == 3


def test_writer_lock_timeout_returns_503_and_preserves_data(settings, csv_text):
    s = replace(settings, busy_timeout_ms=150)
    c = TestClient(create_app(s, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    c.post("/api/ingest")
    w = db.connect(s.db_file)
    w.execute("BEGIN IMMEDIATE")  # another writer holds the lock
    try:
        r = c.post("/api/ingest")
        assert r.status_code == 503 and r.headers.get("retry-after") == "2"
    finally:
        w.execute("ROLLBACK")
    assert c.get("/api/observations").json()["total"] == 3
    assert c.post("/api/ingest").status_code == 200  # lock released; no stuck 'running' row
    assert ingest_mod._lock.locked() is False


def test_failed_batch_rolls_back_atomically(settings, csv_text, monkeypatch):
    c = TestClient(create_app(settings, make_client_factory(lambda r: httpx.Response(200, text=csv_text))))
    import sqlite3
    orig = sqlite3.Connection

    class Boom(Exception):
        pass

    conn = db.connect(settings.db_file)
    cl = FirmsClient("TESTKEY_SYNTHETIC_0000", "https://example.test/api/area/csv", transport=httpx.MockTransport(lambda r: httpx.Response(200, text=csv_text)))
    conn.execute("CREATE TRIGGER fail_on_second BEFORE INSERT ON observations WHEN (SELECT COUNT(*) FROM observations) >= 1 BEGIN SELECT RAISE(ABORT,'boom'); END")
    try:
        ingest_mod.run_ingest(conn, cl, settings)
    except sqlite3.IntegrityError:
        pass
    assert conn.execute("SELECT COUNT(*) c FROM observations").fetchone()["c"] == 0  # whole source batch rolled back
    assert conn.execute("SELECT status FROM ingestion_runs ORDER BY id DESC LIMIT 1").fetchone()["status"] == "failed"
