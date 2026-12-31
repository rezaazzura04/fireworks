"""POST /api/ingest: a request refused as BUSY (409) asked nothing from NASA, so it must not use up the rate-limit window,
while a request that really ran (even a failing one) must. SYNTHETIC data, fake FIRMS transport."""
import threading
import time
from collections import Counter
from dataclasses import replace

import httpx

from app import db
from app.main import create_app
import app.ingest as ing
from tests.asgi_helpers import asgi_request
from tests.conftest import make_client_factory, mk_settings


def build(tmp_path, csv_text, interval, handler=None, **kw):
    s = replace(mk_settings(tmp_path), ingest_min_interval_seconds=interval, **kw)
    return s, create_app(s, make_client_factory(handler or (lambda r: httpx.Response(200, text=csv_text))))


def post(app):
    return asgi_request(app, "POST", "/api/ingest")[0]


def test_busy_refusal_does_not_consume_the_window_in_process_lock(tmp_path, csv_text):
    _, app = build(tmp_path, csv_text, interval=30)
    assert ing._lock.acquire(blocking=False)         # another ingest (e.g. the scheduler thread) is running in this process
    try:
        assert post(app) == 409
        assert post(app) == 409                      # still busy -> still 409, never 429
    finally:
        ing._lock.release()
    assert post(app) == 200                          # the moment it is free the request goes through: the window was NOT spent by the 409s


def test_busy_refusal_does_not_consume_the_window_db_guard(tmp_path, csv_text):
    """The other busy path: a 'running' row written by ANOTHER process sharing the SQLite file."""
    s, app = build(tmp_path, csv_text, interval=30)
    c = db.connect(s.db_file, s.busy_timeout_ms)
    try:
        with db.write_tx(c):
            c.execute("INSERT INTO ingestion_runs (started_at, status, trigger, sources) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ','now'), 'running', 'scheduled', 'x')")
        assert post(app) == 409
        with db.write_tx(c):
            c.execute("UPDATE ingestion_runs SET status='ok', finished_at=started_at WHERE status='running'")
    finally:
        c.close()
    assert post(app) == 200


def test_an_accepted_request_still_closes_the_window(tmp_path, csv_text):
    _, app = build(tmp_path, csv_text, interval=30)
    assert post(app) == 200
    assert post(app) == 429                          # the protection is intact
    assert post(app) == 429


def test_a_run_that_reached_nasa_and_failed_still_uses_the_window(tmp_path, csv_text):
    """A failing run did spend FIRMS quota, so repeating it immediately is still limited."""
    _, app = build(tmp_path, csv_text, interval=30, handler=lambda r: httpx.Response(500, text="boom"))
    assert post(app) == 200                          # the endpoint answers; the run itself is reported as failed in the body
    assert post(app) == 429


def test_simultaneous_requests_cannot_slip_through_the_window(tmp_path, csv_text):
    """8 callers at the same instant, ingest takes ~0.5 s: exactly ONE is accepted, the rest are 429 (window reserved under a lock)."""
    def slow(r):
        time.sleep(0.5)
        return httpx.Response(200, text=csv_text)
    s, app = build(tmp_path, csv_text, interval=30, handler=slow)
    codes, barrier = [], threading.Barrier(8)

    def worker():
        barrier.wait()
        codes.append(post(app))
    ts = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert Counter(codes) == {200: 1, 429: 7}
    c = db.connect(s.db_file)
    try:
        assert c.execute("SELECT COUNT(*) FROM ingestion_runs WHERE trigger='manual'").fetchone()[0] == 1   # one real run, not eight
    finally:
        c.close()


def test_with_the_window_off_simultaneous_requests_never_double_ingest(tmp_path, csv_text):
    """Interval 0 disables the window; the busy guard alone must keep runs from overlapping: every refusal is a clean 409, never a 5xx."""
    def slow(r):
        time.sleep(0.5)
        return httpx.Response(200, text=csv_text)
    s, app = build(tmp_path, csv_text, interval=0, handler=slow)
    codes, barrier = [], threading.Barrier(6)

    def worker():
        barrier.wait()
        codes.append(post(app))
    ts = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert set(codes) <= {200, 409} and 200 in codes
    c = db.connect(s.db_file)
    try:
        assert c.execute("SELECT COUNT(*) FROM ingestion_runs WHERE trigger='manual'").fetchone()[0] == codes.count(200)
        assert c.execute("SELECT COUNT(*) FROM ingestion_runs WHERE status='running'").fetchone()[0] == 0
    finally:
        c.close()


def test_refused_requests_never_reserve_the_window(tmp_path, csv_text):
    """Foreign Origin / wrong client / bad token are rejected BEFORE the rate limiter: they cannot lock out the real user."""
    _, app = build(tmp_path, csv_text, interval=30)
    assert asgi_request(app, "POST", "/api/ingest", headers={"Origin": "https://evil.example"})[0] == 403
    assert asgi_request(app, "POST", "/api/ingest", client=("203.0.113.9", 1))[0] == 403
    assert asgi_request(app, "POST", "/api/ingest", headers={"X-Forwarded-For": "1.2.3.4"})[0] == 403
    assert post(app) == 200
