"""End-to-end smoke test of the RUNNING application (a real uvicorn process), against a LOCAL FAKE FIRMS server.

    cd backend && python -m scripts.e2e_smoke [--reload] [--keep-logs]

What it proves: process wiring, the scheduler thread really runs by itself (also under --reload, exactly once), ingest + dedup,
per-product status and failure recovery, token auth + rate limit, streaming export, secrets absent from logs, clean shutdown.
What it does NOT prove: anything about NASA (the "FIRMS" here is synthetic and local) or about the browser UI.
Runs entirely in a temp directory; your database and .env are never touched."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
KEY, TOKEN = "SMOKE_TEST_KEY_0000", "smoke-token-0123456789abcdef"
HDR = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
SAT = {"VIIRS_SNPP_NRT": "N", "VIIRS_NOAA20_NRT": "N20", "VIIRS_NOAA21_NRT": "N21"}
STATE = {"noaa21_down": True, "requests": 0}
# Fixed for the whole run: a real FIRMS serves the SAME observations again and again, so re-fetching must produce duplicates.
# (Computing "now - 10 min" per request made the data change when the minute rolled over and the dedup check flaky.)
BASE_TIME = datetime.now(timezone.utc) - timedelta(minutes=10)


class FakeFirms(BaseHTTPRequestHandler):
    def do_GET(self):  # /api/area/csv/{key}/{source}/{area}/{days}
        STATE["requests"] += 1
        parts = self.path.split("/")
        source = parts[5] if len(parts) > 5 else ""
        if parts[4:5] != [KEY]:
            return self._send(200, "Invalid MAP_KEY.")
        if source == "VIIRS_NOAA21_NRT" and STATE["noaa21_down"]:
            return self._send(500, "boom")
        t = BASE_TIME
        rows = "".join(f"{-2 - i * 0.01:.2f},{113 + i * 0.01:.2f},330,0.4,0.4,{t:%Y-%m-%d},{t:%H%M},{SAT.get(source, 'N')},VIIRS,{'h' if i % 3 == 0 else 'n'},2.0NRT,300,{5 + i},D\n" for i in range(20))
        self._send(200, HDR + rows)

    def _send(self, code, body):
        self.send_response(code); self.send_header("Content-Type", "text/csv"); self.end_headers(); self.wfile.write(body.encode())

    def log_message(self, *a):
        pass


results: list[tuple[bool, str]] = []


def check(ok: bool, what: str, detail: str = "") -> bool:
    results.append((ok, what))
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}{(' - ' + detail) if detail and not ok else ''}")
    return ok


def http(method, url, token=None, expect_json=True):
    req = urllib.request.Request(url, method=method, headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            return r.status, (json.loads(body) if expect_json else body), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, None, {k.lower(): v for k, v in e.headers.items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reload", action="store_true", help="run uvicorn with --reload (must still produce exactly one scheduler)")
    ap.add_argument("--keep-logs", action="store_true")
    a = ap.parse_args(argv)
    tmp = Path(tempfile.mkdtemp(prefix="ifi_smoke_"))
    fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeFirms)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = {**os.environ, "FIRMS_MAP_KEY": KEY, "FIRMS_BASE_URL": f"http://127.0.0.1:{fake.server_address[1]}/api/area/csv",
           "FIRMS_SOURCES": "VIIRS_SNPP_NRT,VIIRS_NOAA20_NRT,VIIRS_NOAA21_NRT", "DATABASE_PATH": str(tmp / "smoke.db"),
           "SCHEDULER_ENABLED": "true", "INGEST_INTERVAL_MINUTES": "5", "SCHEDULER_INITIAL_DELAY_SECONDS": "1",
           "INGEST_TOKEN": TOKEN, "INGEST_MIN_INTERVAL_SECONDS": "2", "PROVINCES_ENABLED": "false", "FIRMS_MAX_RETRIES": "0",
           "SOURCE_RETIREMENTS": "VIIRS_SNPP_NRT=2020-01-01T00:00:00Z"}   # SNPP declared retired: it must still be fetched and stored
    log = tmp / "server.log"
    cmd = [sys.executable, "-m", "uvicorn", "app.main:get_app", "--factory", "--host", "127.0.0.1", "--port", str(port)] + (["--reload"] if a.reload else [])
    print(f"starting: {' '.join(cmd[2:])}\n(fake FIRMS on port {fake.server_address[1]}, app on port {port}, temp dir {tmp})")
    with open(log, "wb") as lf:
        proc = subprocess.Popen(cmd, cwd=BACKEND, env=env, stdout=lf, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 40
        up = False
        while time.time() < deadline and not up:
            try:
                up = http("GET", f"{base}/api/health")[0] == 200
            except Exception:
                time.sleep(0.4)
        if not check(up, "server starts and /api/health answers"):
            return 1
        print("scheduler:")
        h = {}
        for _ in range(60):
            h = http("GET", f"{base}/api/health")[1]
            if h["scheduler"]["ticks"] >= 1:
                break
            time.sleep(0.5)
        sch = h["scheduler"]
        check(sch["enabled"] and sch["running"], "scheduler reports enabled and running", str(sch))
        check(sch["ticks"] >= 1 and sch["last_result"] in ("ok", "partial"), "it ran BY ITSELF (no POST was made)", str(sch))
        check(bool(sch["next_tick_at"]) and 240 <= (datetime.strptime(sch["next_tick_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds() <= 305, "next_tick_at is about one interval ahead", sch["next_tick_at"])
        con = sqlite3.connect(tmp / "smoke.db")
        scheduled = con.execute("SELECT COUNT(*) FROM ingestion_runs WHERE trigger='scheduled'").fetchone()[0]
        time.sleep(3)  # a second scheduler would have ticked by now; the DB guard would have to block it for this to stay 1
        scheduled2 = con.execute("SELECT COUNT(*) FROM ingestion_runs WHERE trigger='scheduled'").fetchone()[0]
        check(scheduled == 1 and scheduled2 == 1, "exactly ONE scheduled ingest run recorded (no duplicated ingestion)" + (" under --reload" if a.reload else ""), f"{scheduled}/{scheduled2}")
        print("ingest result and per-product status:")
        h = http("GET", f"{base}/api/health")[1]
        by = {x["source"]: x for x in h["sources"]}
        check(h["database"]["observation_count"] > 0, "observations were stored", str(h["database"]))
        check(by["VIIRS_NOAA20_NRT"]["state"] == "fresh" and by["VIIRS_SNPP_NRT"]["state"] == "fresh", "healthy products are 'fresh'")
        check(by["VIIRS_NOAA21_NRT"]["state"] == "ingest_failed" and "500" in (by["VIIRS_NOAA21_NRT"]["last_error"] or ""), "the failing product is reported on its own, with its error")
        check(h["data_status"]["state"] == "degraded", "overall state is 'degraded' (partial source failure), not hidden", h["data_status"]["state"])
        check(by["VIIRS_SNPP_NRT"]["lifecycle"] == "retired" and by["VIIRS_SNPP_NRT"]["state"] == "fresh" and by["VIIRS_SNPP_NRT"]["last_rows"]["inserted"] > 0
              and by["VIIRS_NOAA20_NRT"]["lifecycle"] == by["VIIRS_NOAA21_NRT"]["lifecycle"] == "active",
              "a product declared retired is labelled so, is STILL fetched and its data stored", str({k: v["lifecycle"] for k, v in by.items()}))
        check(h["data_status"]["source_basis"] == "active_partial", "source_basis says the result rests on active products, one of which failed", str(h["data_status"].get("source_basis")))
        print("ingest endpoint:")
        check(http("POST", f"{base}/api/ingest")[0] == 401, "no token -> 401")
        check(http("POST", f"{base}/api/ingest", token="nope")[0] == 401, "wrong token -> 401")
        before = http("GET", f"{base}/api/health")[1]["database"]["observation_count"]
        time.sleep(2.2)
        st, r1, _ = http("POST", f"{base}/api/ingest", token=TOKEN)
        check(st == 200 and r1["rows_inserted"] == 0 and r1["rows_duplicate"] > 0, "valid token ingests; the same data is de-duplicated", str(r1))
        check(http("POST", f"{base}/api/ingest", token=TOKEN)[0] == 429, "a second trigger inside the window -> 429")
        check(http("GET", f"{base}/api/health")[1]["database"]["observation_count"] == before, "row count unchanged by the duplicate ingest")
        print("recovery:")
        STATE["noaa21_down"] = False
        time.sleep(2.2)
        st, r2, _ = http("POST", f"{base}/api/ingest", token=TOKEN)
        h = http("GET", f"{base}/api/health")[1]
        by = {x["source"]: x for x in h["sources"]}
        check(st == 200 and r2["status"] == "ok" and by["VIIRS_NOAA21_NRT"]["state"] == "fresh" and h["data_status"]["state"] == "fresh", "failed product recovers; overall state returns to 'fresh'", str(h["data_status"]))
        check(h["data_status"]["source_basis"] == "active_ok", "after the recovery the basis is active_ok", str(h["data_status"].get("source_basis")))
        print("export:")
        total = http("GET", f"{base}/api/observations?limit=1")[1]["total"]
        st, body, hd = http("GET", f"{base}/api/observations/export.csv", expect_json=False)
        rows = body.decode("utf-8-sig").strip().split("\r\n")
        check(st == 200 and body.startswith(b"\xef\xbb\xbf") and len(rows) - 1 == total == int(hd["x-export-row-count"]), "CSV export row count == table total == header", f"{len(rows) - 1}/{total}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15); code = proc.returncode
        except subprocess.TimeoutExpired:
            proc.kill(); code = None
        fake.shutdown()
    print("shutdown and logs:")
    text = log.read_text(errors="replace")
    check(code is not None, "process stops when terminated (no hang)")
    check(KEY not in text and TOKEN not in text, "neither the MAP_KEY nor the ingest token appears in the server log")
    check("Traceback" not in text, "no traceback in the server log", text[-400:] if "Traceback" in text else "")
    if a.keep_logs:
        print(f"log kept at {log}")
    failed = [w for ok, w in results if not ok]
    print(f"\nSMOKE TEST {'PASSED' if not failed else 'FAILED'}: {len(results) - len(failed)}/{len(results)} checks (synthetic local FIRMS; says nothing about NASA or the browser)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
