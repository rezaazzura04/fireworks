"""Measure query and backfill performance on a SYNTHETIC database (random coordinates and times; never real fire data).
    python -m scripts.benchmark_db --rows 500000 [--with-export]
Builds a temporary database, times the endpoints the dashboard polls and uses, then times a full province back-fill.
Numbers depend on YOUR hardware; run it on your machine before deciding about indexes or batch sizes."""
from __future__ import annotations

import argparse
import random
import statistics
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import shapely

from app import db
from app.boundaries import load_boundaries
from app.config import Settings
from app.main import create_app
from app.provinces import attribute_pending

FMT = "%Y-%m-%dT%H:%M:%SZ"


def land_points(b, n, rng):
    """Random points inside random province polygons (so attribution does real point-in-polygon work)."""
    out, bounds = [], [g.bounds for g in b.geoms]
    while len(out) < n:
        i = rng.randrange(len(b.geoms))
        x0, y0, x1, y1 = bounds[i]
        xs, ys = np.array([rng.uniform(x0, x1) for _ in range(64)]), np.array([rng.uniform(y0, y1) for _ in range(64)])
        keep = shapely.contains_xy(b.geoms[i], xs, ys)
        out += [(float(y), float(x)) for x, y, k in zip(xs, ys, keep) if k]
    return out[:n]


def timed(label, fn, runs=3):
    ms = []
    for _ in range(runs):
        t = time.perf_counter(); fn(); ms.append((time.perf_counter() - t) * 1000)
    print(f"  {label:<46}{statistics.median(ms):>9.1f} ms  (min {min(ms):.1f}, max {max(ms):.1f})")
    return statistics.median(ms)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=500_000)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--land-fraction", type=float, default=0.7)
    ap.add_argument("--with-export", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--db", help="keep the synthetic database at this path (default: a temporary file)")
    ap.add_argument("--reuse", action="store_true", help="measure an existing --db file instead of generating rows")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    tmp = Path(a.db) if a.db else Path(tempfile.mkdtemp()) / "bench.db"
    reuse = bool(a.reuse and tmp.exists())
    s = Settings(database_path=str(tmp), provinces_enabled=True, sources=("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")).validate()
    b, status = load_boundaries(s)
    from fastapi.testclient import TestClient
    client = TestClient(create_app(s))
    conn = db.connect(s.db_file)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    if reuse:  # anchor "now" to the newest generated row so windows line up with the data
        now = datetime.strptime(conn.execute("SELECT MAX(acq_datetime_utc) FROM observations").fetchone()[0], FMT).replace(tzinfo=timezone.utc)
    n_land = int(a.rows * a.land_fraction) if b and not reuse else 0
    pts = [] if reuse else (land_points(b, n_land, rng) if b else []) + [(rng.uniform(-11, 6), rng.uniform(95, 141)) for _ in range(a.rows - n_land)]
    rng.shuffle(pts)
    sats = [("VIIRS_SNPP_NRT", "N"), ("VIIRS_NOAA20_NRT", "N20"), ("VIIRS_NOAA21_NRT", "N21")]
    t0 = time.perf_counter()
    rows = []
    for i, (la, lo) in enumerate(pts):
        src, sat = sats[i % 3]
        ts = (now - timedelta(minutes=rng.randrange(a.days * 1440))).strftime(FMT)
        rows.append((src, sat, ts, la, lo, rng.lognormvariate(2, 1), rng.choice("lnnnnh"), "x"))
    with db.write_tx(conn):
        conn.executemany("INSERT OR IGNORE INTO observations (source,satellite,acq_datetime_utc,latitude,longitude,frp_mw,confidence,first_ingested_at) VALUES (?,?,?,?,?,?,?,?)", rows)
    n = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    print(f"synthetic database: {n:,} rows over {a.days} days, boundaries: {status}, insert {time.perf_counter() - t0:.1f}s, file {tmp.stat().st_size / 1e6:.0f} MB")
    if b and not reuse:
        t = time.perf_counter()
        done = attribute_pending(conn, b)
        el = time.perf_counter() - t
        print(f"province back-fill: {done:,} rows in {el:.1f}s = {done / el:,.0f} rows/s (batch 5000)")
    conn.execute("ANALYZE")
    since = lambda h: (now - timedelta(hours=h)).strftime(FMT)
    g = client.get
    print("endpoint timings (median of 3, TestClient in-process, includes JSON):")
    r = {}
    r["health"] = timed("GET /api/health  (polled by the frontend)", lambda: g("/api/health"))
    r["summary24"] = timed("GET /api/summary 24 h", lambda: g("/api/summary", params={"start": since(24)}))
    r["summary30"] = timed("GET /api/summary 30 d", lambda: g("/api/summary", params={"start": since(720)}))
    r["points"] = timed("GET /api/points 3 d (limit 20000)", lambda: g("/api/points", params={"start": since(72)}))
    r["obs"] = timed("GET /api/observations page 1 (25)", lambda: g("/api/observations", params={"limit": 25}))
    r["obsdeep"] = timed("GET /api/observations offset 100000", lambda: g("/api/observations", params={"limit": 25, "offset": 100000}))
    r["obsprov"] = timed("GET /api/observations province+30 d", lambda: g("/api/observations", params={"province": "Kalimantan Tengah", "start": since(720), "limit": 25}))
    r["ts"] = timed("GET /api/analytics/timeseries day, all", lambda: g("/api/analytics/timeseries", params={"bucket": "day"}))
    r["bd"] = timed("GET /api/analytics/breakdown, all", lambda: g("/api/analytics/breakdown"))
    r["prov"] = timed("GET /api/regions/provinces 30 d", lambda: g("/api/regions/provinces", params={"start": since(720)}))
    r["grid"] = timed("GET /api/regions/grid 30 d", lambda: g("/api/regions/grid", params={"start": since(720)}))
    r["facets"] = timed("GET /api/facets", lambda: g("/api/facets"))
    if a.with_export:
        t = time.perf_counter(); resp = g("/api/observations/export.csv"); el = time.perf_counter() - t
        print(f"  export.csv (all {n:,} rows): {el:.1f}s, {len(resp.content) / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
