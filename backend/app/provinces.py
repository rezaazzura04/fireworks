"""Attribute stored observations to provinces (startup backfill / re-attribution)."""
from __future__ import annotations

import logging
import sqlite3

from .boundaries import Boundaries
from .db import write_tx

log = logging.getLogger("ifi.provinces")


def attribute_pending(conn: sqlite3.Connection, b: Boundaries, batch: int = 5000) -> int:
    """Attribute every row whose province_ver differs from the current boundary version (NULL included).
    Batched; each batch is one atomic transaction; safe if two workers run it (same values are written)."""
    done = 0
    while True:
        rows = conn.execute("SELECT id, latitude, longitude FROM observations WHERE province_ver IS NOT ? ORDER BY id LIMIT ?",
                            (b.version, batch)).fetchall()
        if not rows:
            return done
        names = b.attribute_many([(r["latitude"], r["longitude"]) for r in rows])
        with write_tx(conn):
            conn.executemany("UPDATE observations SET province=?, province_ver=? WHERE id=?",
                             [(n, b.version, r["id"]) for n, r in zip(names, rows)])
        done += len(rows)
        log.info("province attribution: %d rows", done)


def coverage(conn: sqlite3.Connection, clause: str, args: list) -> dict:
    r = conn.execute(f"""SELECT COUNT(DISTINCT province) provs, COALESCE(SUM(province IS NOT NULL),0) attributed,
                         COALESCE(SUM(province IS NULL AND province_ver IS NOT NULL),0) unmatched,
                         COALESCE(SUM(province_ver IS NULL),0) pending, COUNT(*) total FROM observations {clause}""", args).fetchone()
    return {"provinces": r["provs"], "attributed": r["attributed"], "unmatched": r["unmatched"], "pending": r["pending"], "total": r["total"]}
