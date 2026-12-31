"""Streaming CSV export (Excel-friendly: UTF-8 BOM, CRLF, one header row).

Memory stays flat: rows are read with fetchmany() and emitted in chunks, never loaded all at once, and the
browser downloads the response directly (the frontend never holds the data). The export is pinned to a
`max_id` snapshot taken when the request starts, so rows ingested meanwhile cannot make the file disagree
with the row count in the header/metadata.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from . import db

WIB = timezone(timedelta(hours=7))
FMT = "%Y-%m-%dT%H:%M:%SZ"
COLUMNS = ["acq_datetime_utc", "acq_datetime_wib", "latitude", "longitude", "frp_mw", "confidence",
           "satellite", "instrument", "daynight", "source", "province"]
CHUNK = 5000


def safe_text(v) -> str:
    """Neutralize spreadsheet formula injection in TEXT fields only (numeric columns are never altered)."""
    if v is None:
        return ""
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _num(v) -> str:
    return "" if v is None else repr(float(v)) if isinstance(v, float) else str(v)


def _wib(utc: str) -> str:
    return datetime.strptime(utc, FMT).replace(tzinfo=timezone.utc).astimezone(WIB).strftime("%Y-%m-%dT%H:%M:%S+07:00")


def row_to_csv(r) -> list[str]:
    return [r["acq_datetime_utc"], _wib(r["acq_datetime_utc"]), _num(r["latitude"]), _num(r["longitude"]),
            _num(r["frp_mw"]), safe_text(r["confidence"]), safe_text(r["satellite"]),
            safe_text(r["instrument"]), safe_text(r["daynight"]), safe_text(r["source"]), safe_text(r["province"])]


def metadata_lines(total: int, filters: dict, exported_at: str) -> list[str]:
    shown = "; ".join(f"{k}={v}" for k, v in filters.items() if v) or "none"
    return [
        "# FireWorks - Indonesia Fire Intelligence - observation export",
        "# Source: NASA FIRMS VIIRS 375 m active fire (product in the 'source' column)",
        f"# Exported at (UTC): {exported_at}",
        f"# Filters: {shown}",
        f"# Rows: {total}",
        "# Times: acq_datetime_utc is UTC; acq_datetime_wib is UTC+7 (WIB)",
        "# Note: satellite detections are not confirmed fires; counts are not numbers of fire events",
    ]


def stream_csv(db_file: Path, busy_timeout_ms: int, clause: str, args: list, order_sql: str, max_id: int,
               total: int, filters: dict, with_metadata: bool) -> Iterator[bytes]:
    """Generator owning its OWN connection (the request-scoped one may be closed before streaming ends)."""
    conn = db.connect(db_file, busy_timeout_ms)
    try:
        yield "\ufeff".encode("utf-8")
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        if with_metadata:
            for line in metadata_lines(total, filters, datetime.now(timezone.utc).strftime(FMT)):
                buf.write(line + "\r\n")
        w.writerow(COLUMNS)
        yield buf.getvalue().encode("utf-8")
        scoped = f"{clause} AND id <= ?" if clause else "WHERE id <= ?"
        with db.read_tx(conn):
            cur = conn.execute(
                f"""SELECT acq_datetime_utc, latitude, longitude, frp_mw, confidence, satellite, instrument,
                    daynight, source, province FROM observations {scoped} ORDER BY {order_sql}""", [*args, max_id])
            while True:
                rows = cur.fetchmany(CHUNK)
                if not rows:
                    break
                buf = io.StringIO()
                w = csv.writer(buf, lineterminator="\r\n")
                w.writerows(row_to_csv(r) for r in rows)
                yield buf.getvalue().encode("utf-8")
    finally:
        conn.close()
