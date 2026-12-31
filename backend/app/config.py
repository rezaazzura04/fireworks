"""Server-side configuration. The MAP_KEY lives ONLY here (env var), never in the frontend."""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

from .firms_client import KNOWN_SOURCES

BACKEND_DIR = Path(__file__).resolve().parent.parent
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")  # also prevents path/query injection into the request URL
RETIRE_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class ConfigError(ValueError):
    pass


def parse_area(area: str) -> tuple[float, float, float, float]:
    try:
        parts = [float(p) for p in area.split(",")]
    except ValueError:
        raise ConfigError("FIRMS_AREA must be 'west,south,east,north' numbers") from None
    if len(parts) != 4 or not all(math.isfinite(p) for p in parts):
        raise ConfigError("FIRMS_AREA must have exactly 4 finite numbers: west,south,east,north")
    w, s, e, n = parts
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ConfigError("FIRMS_AREA out of bounds or west>=east / south>=north (max -180,-90,180,90)")
    return w, s, e, n


@dataclass(frozen=True)
class Settings:
    map_key: str = field(default="", repr=False)  # repr=False: never print the key
    base_url: str = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
    sources: tuple[str, ...] = ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")
    area: str = "95,-11.5,141.5,6.5"  # west,south,east,north
    day_range: int = 2
    timeout_seconds: float = 30.0
    max_retries: int = 3
    database_path: str = "data/fire.db"
    stale_after_minutes: int = 360
    # Newest acquisition older than this (but not yet stale) is 'delayed'. Heuristic default: tune with scripts.analyze_freshness.
    delayed_after_minutes: int = 180
    # Ingestion quality gate: a product whose response has MORE than this share of rejected rows (rejected / (accepted + rejected)) is recorded
    # as 'partial' instead of 'ok'. The comparison is strict (a ratio exactly equal to the threshold is still 'ok'). 0 = any rejected row degrades
    # the product; 1 = never degrade on ratio alone (a response in which EVERY row is rejected is always a failure, whatever this value is).
    max_reject_ratio: float = 0.10
    # Browsers treat localhost and 127.0.0.1 as DIFFERENT origins, so both loopback spellings of the dev server are listed explicitly.
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    busy_timeout_ms: int = 5000
    ingest_lock_ttl_minutes: int = 30
    # Scheduler is OPT-IN: otherwise every `uvicorn --reload` restart would call NASA and spend quota.
    scheduler_enabled: bool = False
    ingest_interval_minutes: int = 15
    scheduler_initial_delay_seconds: int = 10
    export_max_rows: int = 1_000_000
    provinces_enabled: bool = True
    province_geojson: str = "data/boundaries/indonesia-38-provinces.geojson"
    province_name_property: str = "PROVINSI"
    # 0 = strict point-in-polygon. >0 = also accept points outside every polygon but within this distance.
    province_snap_km: float = 0.0
    # /api/ingest is local-development only (NOT authentication; see README "Security")
    ingest_allowed_clients: tuple[str, ...] = ("127.0.0.1", "::1")
    # Optional admin token for POST /api/ingest (Authorization: Bearer ...). Never sent to the frontend.
    ingest_token: str = field(default="", repr=False)
    ingest_allow_remote: bool = False          # only valid together with a token
    ingest_min_interval_seconds: int = 30      # protects the FIRMS quota from repeated manual triggers
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
    # Operator-declared end of a product, as ((SOURCE, "YYYY-MM-DDTHH:MM:SSZ"), ...). EMPTY by default: the code assumes nothing about any product.
    # A declared product is still fetched (so late data is kept and NASA's real behaviour is visible); it is only labelled and no longer drags the overall status down.
    source_retirements: tuple[tuple[str, str], ...] = ()

    def retire_at(self, source: str) -> datetime | None:
        """UTC moment the operator declared this product ended, or None (= no retirement declared; NOT a promise that NASA still serves it)."""
        for name, ts in self.source_retirements:
            if name == source:
                return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return None

    @property
    def key_configured(self) -> bool:
        return bool(self.map_key) and self.map_key != "PASTE_YOUR_KEY_HERE"

    @property
    def province_file(self) -> Path:
        p = Path(self.province_geojson)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def db_file(self) -> Path:
        p = Path(self.database_path)
        return p if p.is_absolute() else BACKEND_DIR / p

    def validate(self) -> "Settings":
        if self.key_configured and not KEY_RE.match(self.map_key):
            raise ConfigError("FIRMS_MAP_KEY has an unexpected format (8-128 chars of A-Z a-z 0-9 _ -)")
        if not self.sources or any(s not in KNOWN_SOURCES for s in self.sources):
            raise ConfigError(f"FIRMS_SOURCES must be a non-empty subset of {KNOWN_SOURCES}")
        parse_area(self.area)
        names = [n for n, _ in self.source_retirements]
        if len(set(names)) != len(names):
            raise ConfigError("SOURCE_RETIREMENTS lists the same product twice")
        for name, ts in self.source_retirements:
            if name not in KNOWN_SOURCES:
                raise ConfigError(f"SOURCE_RETIREMENTS: unknown product {name!r}")
            if not RETIRE_TS_RE.match(ts):
                raise ConfigError("SOURCE_RETIREMENTS timestamps must look like 2026-11-02T13:00:00Z (UTC)")
            try:
                datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                raise ConfigError("SOURCE_RETIREMENTS contains an impossible calendar date/time") from None
        if not 1 <= self.day_range <= 5:
            raise ConfigError("FIRMS_DAY_RANGE must be 1..5 (FIRMS limit)")
        if not (math.isfinite(self.timeout_seconds) and 1 <= self.timeout_seconds <= 120):
            raise ConfigError("FIRMS_TIMEOUT_SECONDS must be 1..120")
        if not 0 <= self.max_retries <= 8:
            raise ConfigError("FIRMS_MAX_RETRIES must be 0..8")
        if not 1 <= self.stale_after_minutes <= 10080:
            raise ConfigError("STALE_AFTER_MINUTES must be 1..10080")
        if not 1 <= self.delayed_after_minutes <= self.stale_after_minutes:
            raise ConfigError("DELAYED_AFTER_MINUTES must be between 1 and STALE_AFTER_MINUTES")
        if self.ingest_token and not re.match(r"^[A-Za-z0-9._~+/=-]{16,128}$", self.ingest_token):
            raise ConfigError("INGEST_TOKEN must be 16-128 characters from A-Z a-z 0-9 . _ ~ + / = -")
        if self.ingest_allow_remote and not self.ingest_token:
            raise ConfigError("INGEST_ALLOW_REMOTE=true requires INGEST_TOKEN (never expose an unauthenticated ingest endpoint)")
        if not 0 <= self.ingest_min_interval_seconds <= 3600:
            raise ConfigError("INGEST_MIN_INTERVAL_SECONDS must be 0..3600")
        if not (isinstance(self.max_reject_ratio, (int, float)) and 0.0 <= self.max_reject_ratio <= 1.0):   # also refuses NaN (comparisons are False)
            raise ConfigError("MAX_REJECT_RATIO must be a number between 0 and 1")
        if not 100 <= self.busy_timeout_ms <= 60000:
            raise ConfigError("BUSY_TIMEOUT_MS must be 100..60000")
        if not 1 <= self.ingest_lock_ttl_minutes <= 1440:
            raise ConfigError("INGEST_LOCK_TTL_MINUTES must be 1..1440")
        if not 5 <= self.ingest_interval_minutes <= 1440:
            raise ConfigError("INGEST_INTERVAL_MINUTES must be 5..1440")
        if not 0 <= self.scheduler_initial_delay_seconds <= 3600:
            raise ConfigError("SCHEDULER_INITIAL_DELAY_SECONDS must be 0..3600")
        if not 1000 <= self.export_max_rows <= 10_000_000:
            raise ConfigError("EXPORT_MAX_ROWS must be 1000..10000000")
        if not (math.isfinite(self.province_snap_km) and 0 <= self.province_snap_km <= 25):
            raise ConfigError("PROVINCE_SNAP_KM must be 0..25")
        if not re.match(r"^[A-Za-z0-9_]{1,40}$", self.province_name_property):
            raise ConfigError("PROVINCE_NAME_PROPERTY must be a simple property name")
        # The MAP_KEY is appended to this URL's path, so it must be https (or a loopback test server) and carry no credentials/query/fragment.
        try:
            u = urlsplit(self.base_url)
            host = u.hostname
        except ValueError:
            raise ConfigError("FIRMS_BASE_URL is not a valid URL") from None
        if not (u.scheme == "https" or (u.scheme == "http" and host in ("127.0.0.1", "localhost"))) or not host:
            raise ConfigError("FIRMS_BASE_URL must be https (http allowed only for localhost test servers)")
        if u.username is not None or u.password is not None or u.query or u.fragment:
            raise ConfigError("FIRMS_BASE_URL must not contain credentials, a query string or a fragment")
        return self


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _retirements(raw: str) -> tuple[tuple[str, str], ...]:
    out = []
    for item in _csv(raw):
        name, sep, ts = item.partition("=")
        if not sep:
            raise ConfigError("SOURCE_RETIREMENTS entries must look like VIIRS_SNPP_NRT=2026-11-02T13:00:00Z")
        out.append((name.strip(), ts.strip()))
    return tuple(out)


def load_settings() -> Settings:
    # NOTE: load_dotenv() does NOT override variables that already exist in the process environment (deliberate, standard behaviour).
    # So a FIRMS_MAP_KEY set in the shell wins over backend/.env. `python -m scripts.check_config` shows which one is in effect without printing it.
    load_dotenv(BACKEND_DIR / ".env")
    e, d = os.environ.get, Settings()

    def num(name: str, default, cast):
        try:
            return cast(e(name, default))
        except (TypeError, ValueError):
            raise ConfigError(f"{name} must be a valid {cast.__name__}") from None

    def flag(name: str, default: bool) -> bool:
        raw = e(name)
        if raw is None or raw.strip() == "":
            return default
        if raw.strip().lower() in ("1", "true", "yes", "on"):
            return True
        if raw.strip().lower() in ("0", "false", "no", "off"):
            return False
        raise ConfigError(f"{name} must be true or false")

    return Settings(
        map_key=e("FIRMS_MAP_KEY", "").strip(),
        base_url=e("FIRMS_BASE_URL", d.base_url).rstrip("/"),
        sources=tuple(_csv(e("FIRMS_SOURCES", ",".join(d.sources)))),
        area=e("FIRMS_AREA", d.area),
        day_range=num("FIRMS_DAY_RANGE", d.day_range, int),
        timeout_seconds=num("FIRMS_TIMEOUT_SECONDS", d.timeout_seconds, float),
        max_retries=num("FIRMS_MAX_RETRIES", d.max_retries, int),
        database_path=e("DATABASE_PATH", d.database_path),
        stale_after_minutes=num("STALE_AFTER_MINUTES", d.stale_after_minutes, int),
        delayed_after_minutes=num("DELAYED_AFTER_MINUTES", d.delayed_after_minutes, int),
        max_reject_ratio=num("MAX_REJECT_RATIO", d.max_reject_ratio, float),
        ingest_token=e("INGEST_TOKEN", "").strip(),
        ingest_allow_remote=flag("INGEST_ALLOW_REMOTE", d.ingest_allow_remote),
        ingest_min_interval_seconds=num("INGEST_MIN_INTERVAL_SECONDS", d.ingest_min_interval_seconds, int),
        cors_origins=tuple(_csv(e("CORS_ORIGINS", ",".join(d.cors_origins)))),
        busy_timeout_ms=num("BUSY_TIMEOUT_MS", d.busy_timeout_ms, int),
        ingest_lock_ttl_minutes=num("INGEST_LOCK_TTL_MINUTES", d.ingest_lock_ttl_minutes, int),
        scheduler_enabled=flag("SCHEDULER_ENABLED", d.scheduler_enabled),
        ingest_interval_minutes=num("INGEST_INTERVAL_MINUTES", d.ingest_interval_minutes, int),
        scheduler_initial_delay_seconds=num("SCHEDULER_INITIAL_DELAY_SECONDS", d.scheduler_initial_delay_seconds, int),
        export_max_rows=num("EXPORT_MAX_ROWS", d.export_max_rows, int),
        provinces_enabled=flag("PROVINCES_ENABLED", d.provinces_enabled),
        province_geojson=e("PROVINCE_GEOJSON", d.province_geojson),
        province_name_property=e("PROVINCE_NAME_PROPERTY", d.province_name_property),
        province_snap_km=num("PROVINCE_SNAP_KM", d.province_snap_km, float),
        source_retirements=_retirements(e("SOURCE_RETIREMENTS", "")),
    ).validate()
