"""Read-only source-quality diagnostic for a FireWorks SQLite database.

    cd backend
    python -m scripts.diagnose_source_quality data\\fire.db                    # --mode auto (default): safe for a stopped OR a running application
    python -m scripts.diagnose_source_quality data\\fire.db --source VIIRS_NOAA20_NRT --since 2026-10-25 --until 2026-10-26
    python -m scripts.diagnose_source_quality data\\fire.db --save-snapshot D:\\snapshots\\fire-20261101.db     # keep a consistent copy for later study
    python -m scripts.diagnose_source_quality data\\fire.db --json > report.json

WHAT IT IS: a description of what is STORED in a database file: per source, row counts, confidence distribution, acquisition-time distribution (per UTC hour, busiest
minutes, burst indicators), FRP and I4-brightness statistics, null counts, duplicate indicators and day-by-day shares. Every number is DATABASE-DERIVED.
WHAT IT IS NOT: an API verification. It cannot say what NASA FIRMS returned, whether a parser was right about a raw CSV, or whether a detection is a real fire.

WHAT IT NEVER DOES (and tests/test_diagnose_source_quality.py checks): write to the database, migrate, ingest, or overwrite a file; import the application (app.*), dotenv or httpx;
open backend/.env; read FIRMS_MAP_KEY or any other environment variable; contact the network. It uses only the Python standard library.

HOW THE DATABASE IS OPENED (SQLite WAL, in plain words). The application runs SQLite in WAL mode: a committed transaction first lands in the `-wal` file and reaches the main
file only at the next checkpoint. So the main file alone can be MISSING committed rows. Copying `fire.db` by hand, or opening it in immutable mode, would silently drop them.
Hence four modes, and the tool never silently ignores committed WAL content:

  auto (default)  looks at the side files. No `-wal` content and no `-journal` -> `immutable`. Otherwise -> `snapshot`. The report says which one was used and why.
  immutable       `mode=ro&immutable=1`: no locks, no side files. Correct ONLY for a stable, checkpointed file (an empty `-wal` or none). If a non-empty `-wal` or a `-journal`
                  is present the tool REFUSES (exit 2) instead of reading a stale view. Use it on a copy made with --save-snapshot, or a database nobody has written to.
  snapshot        SQLite's online backup API from a read-only connection: ONE consistent snapshot that includes every committed WAL transaction, taken while the application keeps
                  running, held in memory (and optionally saved with --save-snapshot). The original's main file and `-wal` are not modified; SQLite itself may create or refresh the
                  `-shm` shared-memory side file while reading (that is how any WAL reader works). The analysis runs on the snapshot, not on the live file.
  readonly        `mode=ro`, reading the live database directly (includes committed WAL; every statement sees one consistent state, but it is not a snapshot).

--save-snapshot PATH writes the snapshot (backup API) to PATH, which must not exist and must not be the source; it is written as `PATH.partial`, integrity-checked, converted
to a single self-contained file (no WAL) and renamed into place; a failed or interrupted run leaves nothing behind. Exit codes: 0 ok, 2 usage / unreadable / refused / not a
FireWorks database."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

REQUIRED_COLUMNS = ("source", "satellite", "acq_datetime_utc", "latitude", "longitude", "confidence")
OPTIONAL_COLUMNS = ("instrument", "frp_mw", "daynight", "bright_ti4", "bright_ti5", "first_ingested_at", "province")
SOURCE_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
WHEN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?Z?$")
BANNER = ("DATABASE-DERIVED RESULTS: a read-only description of what is stored in this file. This is NOT an API verification: nothing below proves what NASA FIRMS "
          "returned, that a parser read a raw CSV correctly, or that a detection is a real fire.")


MODES = ("auto", "immutable", "snapshot", "readonly")


class DiagnosticError(Exception):
    pass


def _uri(path: Path, query: str) -> str:
    return f"file:{quote(str(Path(path).resolve()).replace(os.sep, '/'))}?{query}"


def side_files(path: Path) -> dict:
    """Bytes in the -wal and -journal side files next to the database (0 when absent). Looked at, never opened for writing."""
    def size(suffix):
        f = Path(str(path) + suffix)
        try:
            return f.stat().st_size if f.is_file() else 0
        except OSError:
            return 0
    return {"wal_bytes": size("-wal"), "journal_bytes": size("-journal"), "shm_present": Path(str(path) + "-shm").is_file()}


def _connect(uri: str) -> sqlite3.Connection:
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.execute("PRAGMA query_only=ON")
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
        return conn
    except sqlite3.Error as exc:
        raise DiagnosticError(f"cannot open read-only: {exc.__class__.__name__}: {exc}") from None


def open_readonly(path: Path, *, live: bool = False) -> sqlite3.Connection:
    """Read-only connection. Never creates a file (mode=ro) and refuses writes at the SQL layer too (query_only).
    live=False -> immutable (stable, checkpointed files only); live=True -> mode=ro on the live database (sees committed WAL)."""
    if not Path(path).is_file():
        raise DiagnosticError(f"not a file: {path}")
    return _connect(_uri(path, "mode=ro" + ("" if live else "&immutable=1")))


def _check_destination(source: Path, dest: Path) -> Path:
    dest = Path(dest)
    resolved = dest.resolve()
    src = Path(source).resolve()
    if resolved in (src, Path(str(src) + "-wal"), Path(str(src) + "-shm"), Path(str(src) + "-journal")):
        raise DiagnosticError("--save-snapshot must not be the source database or one of its side files")
    if dest.exists() or Path(str(dest) + ".partial").exists():
        raise DiagnosticError(f"{dest} (or {dest.name}.partial) already exists: refusing to overwrite")
    if not dest.parent.is_dir():
        raise DiagnosticError(f"folder does not exist: {dest.parent}")
    return dest


def open_source(path: Path, mode: str = "auto", *, save_to: Path | None = None) -> tuple[sqlite3.Connection, dict]:
    """Open `path` according to `mode` and return (connection to analyse, access description). See the module docstring for the four modes."""
    if mode not in MODES:
        raise DiagnosticError(f"unknown mode {mode!r}")
    path = Path(path)
    if not path.is_file():
        raise DiagnosticError(f"not a file: {path}")
    if save_to is not None:
        save_to = _check_destination(path, save_to)
    sides = side_files(path)
    active = sides["wal_bytes"] > 0 or sides["journal_bytes"] > 0
    used = ("snapshot" if active else "immutable") if mode == "auto" else mode
    access = {"mode_requested": mode, "mode_used": used, "wal_bytes_at_open": sides["wal_bytes"], "journal_bytes_at_open": sides["journal_bytes"], "wal_shm_present": sides["shm_present"]}
    if mode == "auto":
        access["why"] = ("a non-empty -wal / -journal exists, so committed transactions may not be in the main file yet: using a backup-API snapshot" if active
                         else "no -wal content and no -journal: the main file is complete, using immutable mode (no side effects)")
    if used == "immutable":
        if active:
            raise DiagnosticError(
                f"refusing --mode immutable: {path.name} has {sides['wal_bytes']} bytes in its -wal file and {sides['journal_bytes']} in its -journal file, i.e. committed "
                "transactions that are not in the main file yet. Reading the main file alone would silently leave them out. Use --mode snapshot (or the default --mode auto).")
        access["committed_wal_included"] = "not applicable (no WAL content existed)"
        conn = _connect(_uri(path, "mode=ro&immutable=1"))
        if save_to is not None:
            _save(conn, save_to)
            access["saved_snapshot"] = str(save_to)
        return conn, access
    if used == "readonly":
        access["committed_wal_included"] = "yes (the live database is read directly; not a snapshot)"
        access["note"] = "mode=ro on the live file; SQLite may create or refresh the -shm/-wal side files; the main file and its records are not modified"
        conn = _connect(_uri(path, "mode=ro"))
        if save_to is not None:
            _save(conn, save_to)
            access["saved_snapshot"] = str(save_to)
        return conn, access
    # snapshot: online backup API from a read-only connection
    src = _connect(_uri(path, "mode=ro"))
    try:
        if save_to is not None:
            _save(src, save_to)
            access["saved_snapshot"] = str(save_to)
            snap = _connect(_uri(save_to, "mode=ro&immutable=1"))
        else:
            snap = sqlite3.connect(":memory:")
            try:
                src.backup(snap)
            except sqlite3.Error as exc:
                snap.close()
                raise DiagnosticError(f"backup failed: {exc.__class__.__name__}: {exc}") from None
            snap.execute("PRAGMA query_only=ON")
    finally:
        src.close()
    access["committed_wal_included"] = "yes (online backup API: one consistent snapshot of every committed transaction)"
    access["note"] = ("the analysis ran on the snapshot; the original's main file and -wal were not modified (SQLite may create or refresh the -shm side file while reading, "
                      "as any WAL reader does)")
    return snap, access


def _save(src: sqlite3.Connection, dest: Path) -> None:
    """Backup API -> DEST.partial -> integrity check -> single self-contained file -> atomic rename. Never leaves a partial file behind."""
    partial = Path(str(dest) + ".partial")
    out = None
    try:
        out = sqlite3.connect(partial)
        src.backup(out)
        if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise DiagnosticError("the snapshot failed PRAGMA integrity_check; nothing was kept")
        out.execute("PRAGMA journal_mode=DELETE")          # a self-contained single file: no -wal/-shm needed to read it
        out.commit()
        out.close()
        out = None
        os.replace(partial, dest)
    except (sqlite3.Error, OSError) as exc:
        raise DiagnosticError(f"could not write the snapshot: {exc.__class__.__name__}: {exc}") from None
    finally:
        if out is not None:
            out.close()
        if partial.exists():
            partial.unlink()


def _norm_when(value: str, end: bool) -> str:
    if not WHEN_RE.match(value):
        raise DiagnosticError(f"bad date/time '{value}' (use YYYY-MM-DD or YYYY-MM-DDTHH:MM[:SS], UTC)")
    v = value.replace(" ", "T").rstrip("Z")
    if len(v) == 10:
        v += "T00:00:00"
    elif len(v) == 16:
        v += ":00"
    return v + "Z"


def _pct(n, d):
    return round(100.0 * n / d, 1) if d else None


def _quantile(sorted_values, q):
    if not sorted_values:
        return None
    return sorted_values[min(len(sorted_values) - 1, int(q * len(sorted_values)))]


def _stats(values):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    return {"n": len(v), "min": round(v[0], 2), "p50": round(_quantile(v, .5), 2), "p90": round(_quantile(v, .9), 2), "max": round(v[-1], 2), "mean": round(statistics.fmean(v), 2)}


def analyse(conn: sqlite3.Connection, *, sources=None, since=None, until=None, top_minutes=5, burst_factor=10.0, burst_min_rows=200) -> dict:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(observations)")]
    if not cols:
        raise DiagnosticError("no 'observations' table: this is not a FireWorks database")
    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        raise DiagnosticError(f"'observations' lacks required columns: {', '.join(missing)}")
    have = [c for c in OPTIONAL_COLUMNS if c in cols]
    select = ", ".join(list(REQUIRED_COLUMNS) + have)
    where, args = [], []
    if sources:
        where.append("source IN (%s)" % ",".join("?" * len(sources)))
        args += list(sources)
    if since:
        where.append("acq_datetime_utc >= ?")
        args.append(since)
    if until:
        where.append("acq_datetime_utc < ?")
        args.append(until)
    sql = f"SELECT {select} FROM observations" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY source, acq_datetime_utc"
    idx = {c: i for i, c in enumerate(list(REQUIRED_COLUMNS) + have)}
    by_source: dict[str, list] = defaultdict(list)
    for row in conn.execute(sql, args):
        by_source[row[idx["source"]]].append(row)

    report = {"kind": "database_derived", "banner": BANNER, "filter": {"sources": sources or "all", "since": since, "until": until},
              "columns_present": cols, "optional_columns_missing": [c for c in OPTIONAL_COLUMNS if c not in cols], "sources": {}}
    coords_by_source: dict[str, set] = {}
    coord_minute_sources: dict[tuple, set] = defaultdict(set)
    for src, rows in sorted(by_source.items()):
        g = lambda r, c: r[idx[c]] if c in idx else None
        n = len(rows)
        acq = [g(r, "acq_datetime_utc") for r in rows]
        conf = Counter((g(r, "confidence") or None) for r in rows)
        minutes = Counter(a[:16] for a in acq if a)
        counts = sorted(minutes.values())
        median_per_minute = statistics.median(counts) if counts else None
        threshold = max(burst_min_rows, burst_factor * median_per_minute) if median_per_minute else burst_min_rows
        top = minutes.most_common(top_minutes)
        ti4 = [g(r, "bright_ti4") for r in rows if g(r, "bright_ti4") is not None]
        ti4_max = max(ti4) if ti4 else None
        at_max = [r for r in rows if ti4_max is not None and g(r, "bright_ti4") == ti4_max]
        per_day: dict[str, Counter] = defaultdict(Counter)
        for r in rows:
            per_day[(g(r, "acq_datetime_utc") or "")[:10]][g(r, "confidence") or None] += 1
        coord = Counter((g(r, "latitude"), g(r, "longitude")) for r in rows)
        for r in rows:
            coord_minute_sources[(g(r, "latitude"), g(r, "longitude"), (g(r, "acq_datetime_utc") or "")[:16])].add(src)
        cells = Counter((math.floor(g(r, "latitude")), math.floor(g(r, "longitude"))) for r in rows if g(r, "latitude") is not None and g(r, "longitude") is not None)
        hours = Counter(a[11:13] for a in acq if a)
        nulls = {c: sum(1 for r in rows if r[idx[c]] in (None, "")) for c in idx}
        entry = {
            "rows": n,
            "acquisition_range_utc": [min(acq), max(acq)] if acq else None,
            "satellite_labels": dict(Counter(g(r, "satellite") for r in rows)),
            "instrument_labels": dict(Counter(g(r, "instrument") for r in rows)) if "instrument" in idx else "column absent",
            "confidence": {str(k): {"rows": v, "percent": _pct(v, n)} for k, v in sorted(conf.items(), key=lambda kv: str(kv[0]))},
            "nulls": {c: v for c, v in nulls.items() if v},
            "frp_mw": _stats([g(r, "frp_mw") for r in rows]) if "frp_mw" in idx else "column absent",
            "frp_mw_by_confidence": ({str(k): _stats([g(r, "frp_mw") for r in rows if (g(r, "confidence") or None) == k]) for k in conf} if "frp_mw" in idx else "column absent"),
            "bright_ti4_k": _stats(ti4) if "bright_ti4" in idx else "column absent",
            "rows_at_the_maximum_bright_ti4_in_this_selection": ({"value_k": ti4_max, "rows": len(at_max), "percent": _pct(len(at_max), n),
                                                                  "confidence_of_those_rows": dict(Counter(g(r, "confidence") for r in at_max)),
                                                                  "note": "descriptive only: the maximum is data-driven (a value many rows share can indicate a sensor ceiling); it is not a verdict"}
                                                                 if ti4_max is not None else "no bright_ti4 values"),
            "daynight": dict(Counter(g(r, "daynight") for r in rows)) if "daynight" in idx else "column absent",
            "rows_per_utc_hour": {h: hours[h] for h in sorted(hours)},
            "distinct_acquisition_minutes": len(minutes),
            "median_rows_per_minute": median_per_minute,
            "busiest_minutes": [{"minute_utc": m, "rows": c, "share_of_source_percent": _pct(c, n)} for m, c in top],
            "top_two_minutes_share_percent": _pct(sum(c for _, c in minutes.most_common(2)), n),
            "burst_indicator": {"rule": f"minutes with more than max({burst_min_rows}, {burst_factor:g} x median rows per minute) rows", "threshold_rows": threshold,
                                "minutes": [{"minute_utc": m, "rows": c} for m, c in sorted(minutes.items()) if c > threshold],
                                "note": "a statistical indicator that a minute is unusual, not evidence of an error or of a real event"},
            "per_acquisition_day": {d: {"rows": sum(c.values()), "confidence_percent": {str(k): _pct(v, sum(c.values())) for k, v in sorted(c.items(), key=lambda kv: str(kv[0]))}} for d, c in sorted(per_day.items())},
            "duplicate_indicators": {"coordinates_seen_at_more_than_one_acquisition_time": sum(1 for v in coord.values() if v > 1),
                                     "note": "the database's UNIQUE key (source, satellite, acquisition time, lat, lon) makes exact duplicates impossible; repeated coordinates are normal for static heat sources"},
            "spatial": {"lat_range": [min(k[0] for k in coord), max(k[0] for k in coord)], "lon_range": [min(k[1] for k in coord), max(k[1] for k in coord)],
                        "busiest_1_degree_cells": [{"cell_lat_lon_floor": list(k), "rows": v, "share_percent": _pct(v, n)} for k, v in cells.most_common(3)]} if coord else None,
        }
        if "province" in idx:
            entry["province_attribution"] = {"rows_with_province": n - nulls.get("province", 0), "rows_without_province": nulls.get("province", 0), "percent_with": _pct(n - nulls.get("province", 0), n)}
        report["sources"][src] = entry
    cross = sum(1 for s in coord_minute_sources.values() if len(s) > 1)
    report["cross_source"] = {"same_coordinates_in_the_same_minute_in_more_than_one_source": cross}
    return report


def render(report: dict, db_file: Path, access: dict) -> str:
    out = ["=" * 100, BANNER, "=" * 100, f"database file : {db_file.name}   ({db_file.stat().st_size // 1024} KB)",
           f"access        : mode {access['mode_used']} (requested {access['mode_requested']}); -wal bytes at open {access['wal_bytes_at_open']}, -journal bytes {access['journal_bytes_at_open']}",
           f"committed WAL : {access['committed_wal_included']}"]
    if access.get("why"):
        out.append(f"why           : {access['why']}")
    if access.get("note"):
        out.append(f"note          : {access['note']}")
    if access.get("saved_snapshot"):
        out.append(f"snapshot saved: {access['saved_snapshot']}")
    out.append(f"selection     : sources={report['filter']['sources']}  since={report['filter']['since']}  until={report['filter']['until']}")
    if report["optional_columns_missing"]:
        out.append(f"columns absent: {', '.join(report['optional_columns_missing'])} (the matching sections say 'column absent')")
    if not report["sources"]:
        out.append("\n(no rows match the selection)")
    for src, e in report["sources"].items():
        out += ["", "-" * 100, f"SOURCE {src}   [database-derived]", "-" * 100, f"rows {e['rows']}   acquisition range (UTC) {e['acquisition_range_utc']}"]
        out.append(f"satellite labels {e['satellite_labels']}   instrument labels {e['instrument_labels']}")
        out.append("confidence   " + "   ".join(f"{k}: {v['rows']} ({v['percent']}%)" for k, v in e["confidence"].items()))
        out.append(f"null counts  {e['nulls'] or 'none'}")
        out.append(f"FRP (MW)     {e['frp_mw']}")
        out.append(f"I4 BT (K)    {e['bright_ti4_k']}")
        out.append(f"at the maximum I4 BT of this selection: {e['rows_at_the_maximum_bright_ti4_in_this_selection']}")
        out.append(f"day/night    {e['daynight']}")
        out.append("rows per UTC hour  " + " ".join(f"{h}:{c}" for h, c in e["rows_per_utc_hour"].items()))
        out.append(f"distinct acquisition minutes {e['distinct_acquisition_minutes']}   median rows/minute {e['median_rows_per_minute']}   top-2 minutes hold {e['top_two_minutes_share_percent']}% of the rows")
        out.append("busiest minutes    " + "; ".join(f"{m['minute_utc']}Z {m['rows']} ({m['share_of_source_percent']}%)" for m in e["busiest_minutes"]))
        b = e["burst_indicator"]
        out.append(f"burst indicator ({b['rule']}; threshold {b['threshold_rows']:g}): " + ("; ".join(f"{m['minute_utc']}Z {m['rows']}" for m in b["minutes"]) or "none"))
        out.append("per acquisition day (rows | confidence %): " + "; ".join(f"{d} {v['rows']} | {v['confidence_percent']}" for d, v in e["per_acquisition_day"].items()))
        out.append(f"duplicates   {e['duplicate_indicators']['coordinates_seen_at_more_than_one_acquisition_time']} coordinates seen at >1 acquisition time (exact duplicates are prevented by the UNIQUE key)")
        if e.get("spatial"):
            out.append(f"spatial      lat {e['spatial']['lat_range']} lon {e['spatial']['lon_range']}; busiest 1-degree cells {e['spatial']['busiest_1_degree_cells']}")
        if "province_attribution" in e:
            out.append(f"province attribution {e['province_attribution']}")
    out += ["", f"cross-source: {report['cross_source']['same_coordinates_in_the_same_minute_in_more_than_one_source']} coordinates appear in the same minute in more than one source",
            "", "Reminder: " + BANNER]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("database", type=Path, help="SQLite file (the live one is fine in auto/snapshot mode)")
    ap.add_argument("--source", action="append", help="repeatable; e.g. VIIRS_NOAA20_NRT (default: every source)")
    ap.add_argument("--since", help="acquisition time >= (UTC, YYYY-MM-DD or YYYY-MM-DDTHH:MM[:SS])")
    ap.add_argument("--until", help="acquisition time < (UTC)")
    ap.add_argument("--top-minutes", type=int, default=5)
    ap.add_argument("--burst-factor", type=float, default=10.0)
    ap.add_argument("--burst-min-rows", type=int, default=200)
    ap.add_argument("--mode", choices=MODES, default="auto", help="auto (default) | immutable (stable files only; refuses if WAL content exists) | snapshot (backup API) | readonly (live, mode=ro)")
    ap.add_argument("--live", action="store_true", help="deprecated alias of --mode readonly")
    ap.add_argument("--save-snapshot", type=Path, metavar="PATH", help="also write a consistent, self-contained snapshot to PATH (must not exist)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args(argv)
    mode = "readonly" if a.live else a.mode
    try:
        for s in a.source or []:
            if not SOURCE_RE.match(s):
                raise DiagnosticError(f"bad source name '{s}'")
        if not 1 <= a.top_minutes <= 50 or a.burst_factor <= 0 or a.burst_min_rows < 1:
            raise DiagnosticError("--top-minutes must be 1..50, --burst-factor > 0, --burst-min-rows >= 1")
        since = _norm_when(a.since, False) if a.since else None
        until = _norm_when(a.until, True) if a.until else None
        conn, access = open_source(a.database, mode, save_to=a.save_snapshot)
        try:
            report = analyse(conn, sources=a.source, since=since, until=until, top_minutes=a.top_minutes, burst_factor=a.burst_factor, burst_min_rows=a.burst_min_rows)
        except sqlite3.Error as exc:
            raise DiagnosticError(f"query failed: {exc.__class__.__name__}: {exc}") from None
        finally:
            conn.close()
    except DiagnosticError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report["access"] = access
    print(json.dumps(report, indent=2, default=str) if a.json else render(report, a.database, access))
    return 0


if __name__ == "__main__":
    sys.exit(main())
