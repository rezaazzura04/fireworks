-- Additive: nullable columns, existing rows and constraints untouched.
-- province_ver records WHICH boundary file/settings produced `province` (NULL = not attributed yet).
-- province NULL with province_ver set = attribution was attempted and the point is outside every polygon.
ALTER TABLE observations ADD COLUMN province TEXT;
ALTER TABLE observations ADD COLUMN province_ver TEXT;
CREATE INDEX IF NOT EXISTS idx_obs_province ON observations (province);
