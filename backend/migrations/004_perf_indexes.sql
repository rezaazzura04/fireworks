-- Additive, idempotent, no data change. Added after MEASURING a synthetic 400,000-row / 30-day database (scripts/benchmark_db.py):
--  * idx_obs_pver_null: the health check "are any rows not attributed yet?" was a full table SCAN (39 ms of a 42 ms request,
--    polled by the dashboard). A partial index makes it a constant-time lookup.
--  * idx_obs_cover: time-window aggregates (summary, analytics, rankings) read every row of the window through idx_obs_time and
--    then the table. A covering index lets them run index-only (measured 8x on the main aggregate) for about +26-35 % file size.
--    Creating it on a large existing database takes a few seconds at the first start.
CREATE INDEX IF NOT EXISTS idx_obs_pver_null ON observations (id) WHERE province_ver IS NULL;
CREATE INDEX IF NOT EXISTS idx_obs_cover ON observations (acq_datetime_utc, province, province_ver, confidence, frp_mw, satellite, latitude, longitude);
