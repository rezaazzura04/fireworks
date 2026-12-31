"""Aggregations over the stored observations. Every query takes the SAME Filters/WHERE clause as
/observations, /summary and /points, so totals always reconcile (covered by tests).

Honesty rules: buckets with no stored observations are NOT returned as zero (a day without data is not a day
without fires); the first/last bucket is flagged `partial` when the window/now cuts it; detections without an
FRP value are excluded from FRP sums/statistics and counted separately; regions are GRID CELLS, not provinces."""
from __future__ import annotations

import sqlite3
from array import array
from datetime import datetime, timedelta, timezone

from .filters import Filters

FMT = "%Y-%m-%dT%H:%M:%SZ"
TZ_OFFSET = {"wib": 7, "utc": 0}
GRID_CELLS = (0.25, 0.5, 1.0)


def _mod(tz: str) -> str:
    h = TZ_OFFSET[tz]
    return f", '+{h} hours'" if h else ""


def bucket_expr(bucket: str, tz: str) -> str:
    m = _mod(tz)
    return {
        "day": f"strftime('%Y-%m-%d', acq_datetime_utc{m})",
        "week": f"date(acq_datetime_utc{m}, '-6 days', 'weekday 1')",  # Monday of the local week
        "month": f"strftime('%Y-%m', acq_datetime_utc{m})",
    }[bucket]


def _bounds_utc(label: str, bucket: str, tz: str) -> tuple[datetime, datetime]:
    off = timedelta(hours=TZ_OFFSET[tz])
    if bucket == "month":
        s = datetime.strptime(label + "-01", "%Y-%m-%d")
        e = (s.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        s = datetime.strptime(label, "%Y-%m-%d")
        e = s + timedelta(days=1 if bucket == "day" else 7)
    return (s - off).replace(tzinfo=timezone.utc), (e - off).replace(tzinfo=timezone.utc)


def _and(clause: str, extra: str) -> str:
    return f"{clause} AND {extra}" if clause else f"WHERE {extra}"


def timeseries(conn: sqlite3.Connection, f: Filters, bucket: str, tz: str) -> dict:
    clause, args = f.sql()
    rows = conn.execute(
        f"""SELECT {bucket_expr(bucket, tz)} b, COUNT(*) n, COALESCE(SUM(confidence='h'),0) high,
            COALESCE(SUM(frp_mw),0) frp, COALESCE(SUM(frp_mw IS NULL),0) miss
            FROM observations {clause} GROUP BY b ORDER BY b""", args).fetchall()
    now = datetime.now(timezone.utc)
    start = datetime.strptime(f.start, FMT).replace(tzinfo=timezone.utc) if f.start else None
    end = datetime.strptime(f.end, FMT).replace(tzinfo=timezone.utc) if f.end else None
    points = []
    for r in rows:
        s, e = _bounds_utc(r["b"], bucket, tz)
        partial = e > now or bool(start and s < start) or bool(end and e > end)
        points.append({"bucket": r["b"], "detections": r["n"], "high_confidence": r["high"],
                       "frp_sum_mw": round(r["frp"], 3), "frp_missing_count": r["miss"], "partial": partial})
    missing: list[str] = []
    if bucket == "day" and len(points) >= 2:
        have = {p["bucket"] for p in points}
        d, last = datetime.strptime(points[0]["bucket"], "%Y-%m-%d"), datetime.strptime(points[-1]["bucket"], "%Y-%m-%d")
        while d < last and len(missing) < 366:
            d += timedelta(days=1)
            if d.strftime("%Y-%m-%d") not in have and d < last:
                missing.append(d.strftime("%Y-%m-%d"))
    return {"bucket": bucket, "tz": tz, "points": points, "missing_buckets": missing,
            "note": "Buckets without stored observations are omitted, not zero. 'partial' buckets are cut by the window or by now."}


def _percentiles(conn, clause: str, args: list, ps: tuple[float, ...]) -> list:
    """Nearest-rank (lower) percentiles of the non-null FRP values, from ONE pass: sorted[int(p * (n - 1))].
    Same definition as the earlier per-percentile `ORDER BY ... OFFSET` queries, without sorting the table once per percentile."""
    vals = array("d", (r[0] for r in conn.execute(f"SELECT frp_mw FROM observations {_and(clause, 'frp_mw IS NOT NULL')}", args)))
    if not vals:
        return [None] * len(ps)
    s = sorted(vals)
    return [s[int(p * (len(s) - 1))] for p in ps]


def breakdown(conn: sqlite3.Connection, f: Filters, tz: str) -> dict:
    clause, args = f.sql()
    conf = [dict(detections=r["n"], confidence=r["c"], frp_sum_mw=round(r["frp"], 3)) for r in conn.execute(
        f"""SELECT COALESCE(confidence,'unknown') c, COUNT(*) n, COALESCE(SUM(frp_mw),0) frp
            FROM observations {clause} GROUP BY c ORDER BY n DESC, c""", args)]
    sats = [dict(satellite=r["satellite"], detections=r["n"], high_confidence=r["high"], frp_sum_mw=round(r["frp"], 3),
                 frp_mean_mw=None if r["mean"] is None else round(r["mean"], 3), frp_max_mw=r["mx"]) for r in conn.execute(
        f"""SELECT satellite, COUNT(*) n, COALESCE(SUM(confidence='h'),0) high, COALESCE(SUM(frp_mw),0) frp,
            AVG(frp_mw) mean, MAX(frp_mw) mx FROM observations {clause} GROUP BY satellite ORDER BY n DESC, satellite""", args)]
    t = conn.execute(f"""SELECT COUNT(*) n, COUNT(frp_mw) nf, AVG(frp_mw) mean, MAX(frp_mw) mx,
                         MIN(acq_datetime_utc) first, MAX(acq_datetime_utc) last FROM observations {clause}""", args).fetchone()
    day = f"strftime('%Y-%m-%d', acq_datetime_utc{_mod(tz)})"
    per_day = conn.execute(f"SELECT {day} d, COUNT(*) n FROM observations {clause} GROUP BY d", args).fetchall()   # one scan: days AND peak
    days = len(per_day)
    peak = max(per_day, key=lambda r: (r["n"], r["d"])) if per_day else None                                       # ties -> the latest day
    med, p95 = _percentiles(conn, clause, args, (0.5, 0.95))
    return {
        "tz": tz, "by_confidence": conf, "by_satellite": sats,
        "stats": {"detections": t["n"], "detections_with_frp": t["nf"], "days_with_data": days,
                  "first_acquisition_utc": t["first"], "last_acquisition_utc": t["last"],
                  "peak_day": ({"day": peak["d"], "detections": peak["n"]} if peak else None),
                  "frp_mean_mw": None if t["mean"] is None else round(t["mean"], 3), "frp_max_mw": t["mx"],
                  "frp_median_mw": med, "frp_p95_mw": p95},
        "note": "FRP statistics exclude detections without an FRP value.",
    }


def grid(conn: sqlite3.Connection, f: Filters, cell: float, rank_by: str, limit: int) -> dict:
    assert cell in GRID_CELLS  # interpolated into SQL below: only whitelisted floats
    clause, args = f.sql()
    fl = lambda col: f"(CAST({col}/{cell} AS INTEGER) - ({col}/{cell} < CAST({col}/{cell} AS INTEGER)))"  # floor, also for negatives
    order = "frp DESC" if rank_by == "frp" else "n DESC"
    rows = conn.execute(
        f"""SELECT {fl('latitude')} i, {fl('longitude')} j, COUNT(*) n, COALESCE(SUM(confidence='h'),0) high,
            COALESCE(SUM(frp_mw),0) frp FROM observations {clause} GROUP BY i, j ORDER BY {order}, n DESC, i, j LIMIT ?""",
        [*args, limit]).fetchall()
    total_cells = conn.execute(f"SELECT COUNT(*) c FROM (SELECT 1 FROM observations {clause} GROUP BY {fl('latitude')}, {fl('longitude')})", args).fetchone()["c"]
    cells = [{"rank": k + 1, "lat_min": round(r["i"] * cell, 4), "lat_max": round((r["i"] + 1) * cell, 4),
              "lon_min": round(r["j"] * cell, 4), "lon_max": round((r["j"] + 1) * cell, 4),
              "center_lat": round((r["i"] + 0.5) * cell, 4), "center_lon": round((r["j"] + 0.5) * cell, 4),
              "detections": r["n"], "high_confidence": r["high"], "frp_sum_mw": round(r["frp"], 3)} for k, r in enumerate(rows)]
    return {"cell_degrees": cell, "rank_by": rank_by, "total_cells": total_cells, "cells": cells,
            "note": "Grid cells of the stated size, NOT administrative regions. Province attribution needs validated boundary data."}
