-- Additive: one row per (ingest run, source) so each product's own outcome can be inspected.
-- (ingestion_runs only keeps one aggregate error string per run.) No existing table or column is touched.
CREATE TABLE IF NOT EXISTS ingestion_source_runs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER NOT NULL,          -- ingestion_runs.id (logical reference)
    source         TEXT NOT NULL,             -- e.g. VIIRS_NOAA20_NRT
    finished_at    TEXT NOT NULL,             -- UTC
    status         TEXT NOT NULL,             -- ok | failed
    rows_fetched   INTEGER NOT NULL DEFAULT 0,
    rows_inserted  INTEGER NOT NULL DEFAULT 0,
    rows_rejected  INTEGER NOT NULL DEFAULT 0,
    error          TEXT
);
CREATE INDEX IF NOT EXISTS idx_srcruns_source ON ingestion_source_runs (source, id);
