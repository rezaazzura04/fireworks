-- 005: composite index for the per-product freshness lookup in GET /api/health:
--   SELECT MAX(acq_datetime_utc) FROM observations WHERE source = ?
-- Without it SQLite walks every index entry of that source (the UNIQUE index starts with source but is followed by satellite, not time).
-- Additive and idempotent: no row is read or changed; running it twice is a no-op.
CREATE INDEX IF NOT EXISTS idx_obs_source_time ON observations (source, acq_datetime_utc);
