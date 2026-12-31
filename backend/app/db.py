"""SQLite connection management.

Strategy: ONE CONNECTION PER REQUEST/RUN (never a shared global). WAL mode lets readers proceed while a
single writer works. Connections run in autocommit mode (isolation_level=None) and transactions are
explicit: writes use BEGIN IMMEDIATE (take the write lock up front, wait up to busy_timeout), reads that
issue several queries use one deferred transaction for a consistent snapshot.
check_same_thread=False only because FastAPI may hand a request's connection between worker threads
sequentially; a connection is never used by two threads at once.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+\.sql$")


def connect(db_file: Path, busy_timeout_ms: int = 5000) -> sqlite3.Connection:
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_file, timeout=busy_timeout_ms / 1000, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def write_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


@contextmanager
def read_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Consistent snapshot across several SELECTs."""
    conn.execute("BEGIN")
    try:
        yield conn
    finally:
        conn.execute("ROLLBACK")  # nothing to commit; ends the snapshot


def init_db(db_file: Path, busy_timeout_ms: int = 5000) -> None:
    conn = connect(db_file, busy_timeout_ms)
    try:
        conn.execute("PRAGMA journal_mode=WAL")  # persistent database property
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
        for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if f.name in done:
                continue
            if not _NAME_RE.match(f.name):
                raise ValueError(f"bad migration file name {f.name}")
            try:  # each migration is atomic together with its bookkeeping row
                conn.executescript(
                    f"BEGIN IMMEDIATE;\n{f.read_text()}\nINSERT OR IGNORE INTO schema_migrations (name) VALUES ('{f.name}');\nCOMMIT;"
                )
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
    finally:
        conn.close()
