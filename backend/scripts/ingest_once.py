"""Run ONE ingest cycle from the command line (cron / Windows Task Scheduler friendly).
Uses exactly the same run_ingest() as the API and the scheduler. Never prints the key.
    cd backend && python -m scripts.ingest_once      # exit 0 ok, 1 partial/failed, 2 config error, 3 busy
"""
from __future__ import annotations

import sys

from app import db
from app.config import ConfigError, load_settings
from app.firms_client import FirmsClient
from app.ingest import IngestBusy, run_ingest
from app.boundaries import load_boundaries
from app.logging_setup import install_redaction


def main() -> int:
    try:
        s = load_settings()
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}")
        return 2
    if not s.key_configured:
        print("FIRMS_MAP_KEY is not set in backend/.env")
        return 2
    install_redaction(s.map_key)
    db.init_db(s.db_file, s.busy_timeout_ms)
    conn, client = db.connect(s.db_file, s.busy_timeout_ms), FirmsClient(s.map_key, s.base_url, s.timeout_seconds, s.max_retries)
    try:
        r = run_ingest(conn, client, s, trigger="scheduled", boundaries=load_boundaries(s)[0])
    except IngestBusy as exc:
        print(f"SKIPPED: {exc}")
        return 3
    finally:
        client.close()
        conn.close()
    print(f"{r['status'].upper()}: fetched={r['rows_fetched']} inserted={r['rows_inserted']} "
          f"duplicate={r['rows_duplicate']} rejected={r['rows_rejected']}")
    for e in r["errors"]:
        print("  -", e)
    return 0 if r["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
