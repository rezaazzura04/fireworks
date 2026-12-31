"""Evidence for choosing STALE_AFTER_MINUTES, from YOUR stored data (read-only; changes nothing).

VIIRS satellites are polar-orbiting: observations arrive in bursts (overpasses) with natural gaps. This
clusters acquisition times into overpass groups and reports the gaps between them, then says how many NORMAL
gaps would already be flagged stale by the current threshold.
    cd backend && python -m scripts.analyze_freshness [--days 14] [--cluster-minutes 30]
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import statistics
import sys
from datetime import datetime, timedelta, timezone

from app.config import load_settings

FMT = "%Y-%m-%dT%H:%M:%SZ"
MIN_GAPS_FOR_ADVICE = 6


def overpass_gaps(timestamps: list[str], cluster_minutes: int = 30) -> list[float]:
    """Minutes between the END of one overpass cluster and the START of the next."""
    ts = sorted({datetime.strptime(t, FMT) for t in timestamps})
    if len(ts) < 2:
        return []
    gaps, prev = [], ts[0]
    for t in ts[1:]:
        d = (t - prev).total_seconds() / 60
        if d > cluster_minutes:
            gaps.append(d)
        prev = t
    return gaps


def analyze(timestamps: list[str], current_threshold: int, cluster_minutes: int = 30) -> dict:
    gaps = overpass_gaps(timestamps, cluster_minutes)
    out = {"gap_count": len(gaps), "current_threshold": current_threshold}
    if not gaps:
        return {**out, "enough_data": False}
    g = sorted(gaps)
    p95 = g[min(len(g) - 1, math.ceil(0.95 * len(g)) - 1)]
    exceed = sum(1 for x in gaps if x > current_threshold)
    out.update(enough_data=len(gaps) >= MIN_GAPS_FOR_ADVICE, max_gap=round(max(gaps)), median_gap=round(statistics.median(gaps)),
               p95_gap=round(p95), normal_gaps_over_threshold=exceed,
               suggested_threshold=int(math.ceil((max(gaps) + 60) / 60) * 60))  # longest normal gap + 1 h margin, rounded to hours
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--cluster-minutes", type=int, default=30)
    a = ap.parse_args()
    s = load_settings()
    if not s.db_file.exists():
        print(f"No database at {s.db_file}")
        return 2
    since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime(FMT)
    conn = sqlite3.connect(f"file:{s.db_file}?mode=ro", uri=True)
    ts = [r[0] for r in conn.execute("SELECT DISTINCT acq_datetime_utc FROM observations WHERE acq_datetime_utc >= ?", (since,))]
    conn.close()
    r = analyze(ts, s.stale_after_minutes, a.cluster_minutes)
    print(f"distinct acquisition times (last {a.days} d): {len(ts)}; overpass gaps found: {r['gap_count']}")
    if not r.get("max_gap") and not r.get("enough_data"):
        print("Not enough data to say anything. Collect more days first (the scheduler helps).")
        return 0
    print(f"gap minutes -> median {r['median_gap']}, p95 {r['p95_gap']}, max {r['max_gap']}")
    print(f"current STALE_AFTER_MINUTES={r['current_threshold']}: {r['normal_gaps_over_threshold']} of {r['gap_count']} normal gaps exceed it")
    if r["enough_data"]:
        print(f"suggestion (longest observed normal gap + 1 h margin): STALE_AFTER_MINUTES={r['suggested_threshold']}")
    else:
        print(f"Only {r['gap_count']} gaps; need >= {MIN_GAPS_FOR_ADVICE} before trusting a suggestion. Nothing was changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
