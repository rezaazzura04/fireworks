-- SQLite now; portable to PostgreSQL/PostGIS later (REAL -> DOUBLE PRECISION,
-- add geometry(Point,4326) + GiST index, AUTOINCREMENT -> GENERATED ... AS IDENTITY).
CREATE TABLE IF NOT EXISTS observations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source           TEXT NOT NULL,          -- e.g. VIIRS_NOAA20_NRT
    satellite        TEXT NOT NULL,          -- as reported by FIRMS
    instrument       TEXT,
    acq_datetime_utc TEXT NOT NULL,          -- ISO 8601 UTC (source time)
    latitude         REAL NOT NULL,
    longitude        REAL NOT NULL,
    frp_mw           REAL,
    confidence       TEXT,                   -- l / n / h
    daynight         TEXT,
    bright_ti4       REAL,
    bright_ti5       REAL,
    first_ingested_at TEXT NOT NULL,         -- when WE stored it (distinct from acquisition time)
    UNIQUE (source, satellite, acq_datetime_utc, latitude, longitude)
);
CREATE INDEX IF NOT EXISTS idx_obs_time ON observations (acq_datetime_utc);
CREATE INDEX IF NOT EXISTS idx_obs_sat ON observations (satellite);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL,            -- running | ok | partial | failed
    trigger        TEXT NOT NULL,            -- manual | scheduled
    sources        TEXT NOT NULL,
    rows_fetched   INTEGER NOT NULL DEFAULT 0,
    rows_inserted  INTEGER NOT NULL DEFAULT 0,
    rows_duplicate INTEGER NOT NULL DEFAULT 0,
    rows_rejected  INTEGER NOT NULL DEFAULT 0,
    error          TEXT
);
