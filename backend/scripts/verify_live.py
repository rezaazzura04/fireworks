"""Live verification of the FIRMS integration. Run on a machine WITH network access and a valid key:

    cd backend && python -m scripts.verify_live            # 1-day request per configured source
    python -m scripts.verify_live --source VIIRS_NOAA20_NRT

Read-only: makes real requests and validates them with the production parser. It does NOT write to the
database and never prints the MAP_KEY. Exit code 0 only if every checked source returned valid CSV.
"""
from __future__ import annotations

import argparse
import collections
import sys

from app.config import ConfigError, load_settings
from app.firms_client import FirmsClient, FirmsError, parse_csv, scrub


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", action="append", help="repeatable; default = FIRMS_SOURCES")
    args = ap.parse_args()
    try:
        s = load_settings()
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}")
        return 2
    if not s.key_configured:
        print("FIRMS_MAP_KEY is not set in backend/.env")
        return 2
    client = FirmsClient(s.map_key, s.base_url, s.timeout_seconds, s.max_retries)
    failed = False
    for src in args.source or list(s.sources):
        try:
            body = client.fetch_csv(src, s.area, s.day_range)
            res = parse_csv(body, src)
        except FirmsError as exc:
            print(f"[FAIL] {src}: {scrub(str(exc), s.map_key)}")
            failed = True
            continue
        header = body.splitlines()[0] if body.strip() else ""
        times = sorted(o.acq_datetime_utc for o in res.rows)
        ok = bool(res.rows) and res.rejected == 0
        failed |= not ok
        print(f"[{'OK' if ok else 'FAIL'}] {src}: rows={len(res.rows)} rejected={res.rejected} "
              f"newest={times[-1] if times else '-'} confidence={dict(collections.Counter(o.confidence for o in res.rows))} "
              f"satellites={dict(collections.Counter(o.satellite for o in res.rows))}")
        print(f"       columns: {header}")
        for ex in res.rejected_examples:
            print(f"       rejected example: {ex}")
    client.close()
    print("LIVE CHECK PASSED" if not failed else "LIVE CHECK FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())


