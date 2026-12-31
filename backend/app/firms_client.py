"""NASA FIRMS Area API client (CSV).

URL (official docs, https://firms.modaps.eosdis.nasa.gov/api/area/):
  {base}/{MAP_KEY}/{SOURCE}/{west,south,east,north}/{DAY_RANGE}[/{YYYY-MM-DD}]
  DAY_RANGE is 1..5. Rate limit documented as 5000 transactions / 10 min (larger requests count more).
Status: URL/source/day-range rules checked against the docs text; CSV column rules are NOT yet
verified against a live response (run `python -m scripts.verify_live` on a machine with network + key).
"""
from __future__ import annotations

import csv
import io
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

import httpx

# VIIRS 375 m products documented by FIRMS (NRT = near real time, SP = standard processing)
KNOWN_SOURCES = (
    "VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT",
    "VIIRS_SNPP_SP", "VIIRS_NOAA20_SP", "VIIRS_NOAA21_SP",
)
REQUIRED_COLUMNS = {"latitude", "longitude", "acq_date", "acq_time", "satellite", "confidence", "frp"}
VIIRS_CONFIDENCE = {"l", "n", "h"}  # low / nominal / high (VIIRS 375 m attribute table)
DAYNIGHT = {"D", "N"}
MIN_YEAR = 2012  # first VIIRS data (Suomi NPP launched 2011)
MAX_RETRY_AFTER_SECONDS = 120  # longer waits are surfaced as an error instead of blocking a worker

_NUM_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{1,4}$")
_SAT_RE = re.compile(r"^[A-Za-z0-9_-]{1,16}$")


class FirmsError(Exception):
    """Base error. Messages are scrubbed of the MAP_KEY."""


class FirmsAuthError(FirmsError):
    pass


class FirmsTransientError(FirmsError):
    pass


class FirmsRateLimitError(FirmsTransientError):
    pass


class FirmsFormatError(FirmsError):
    pass


@dataclass
class ParsedObservation:
    source: str
    satellite: str
    instrument: str | None
    acq_datetime_utc: str  # ISO 8601 UTC, e.g. 2026-08-28T01:12:00Z
    latitude: float
    longitude: float
    frp_mw: float | None
    confidence: str | None  # l / n / h
    daynight: str | None
    bright_ti4: float | None
    bright_ti5: float | None


@dataclass
class ParseResult:
    rows: list[ParsedObservation]
    rejected: int
    rejected_examples: list[str]


def scrub(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def _num(raw: str | None, name: str, required: bool = False) -> float | None:
    """Finite decimal number or None (when optional and blank). NaN/Inf/'1_0'/hex are rejected."""
    if raw is None or raw.strip() == "":
        if required:
            raise ValueError(f"{name} missing")
        return None
    s = raw.strip()
    if not _NUM_RE.match(s):
        raise ValueError(f"{name} is not a plain number")
    v = float(s)
    if not math.isfinite(v):
        raise ValueError(f"{name} not finite")
    return v


def _timestamp(date_raw: str | None, time_raw: str | None, now: datetime) -> datetime:
    if date_raw is None or time_raw is None:
        raise ValueError("acq_date/acq_time missing")
    d, t = date_raw.strip(), time_raw.strip()
    if not _DATE_RE.match(d):
        raise ValueError("acq_date must be YYYY-MM-DD")
    if not _TIME_RE.match(t):
        raise ValueError("acq_time must be HHMM")
    t = t.zfill(4)
    hh, mm = int(t[:2]), int(t[2:])
    if hh > 23 or mm > 59:
        raise ValueError("acq_time out of range")
    dt = datetime.strptime(d, "%Y-%m-%d").replace(hour=hh, minute=mm, tzinfo=timezone.utc)  # raises on bad calendar date
    if dt.year < MIN_YEAR:
        raise ValueError("acquisition before VIIRS era")
    if dt > now + timedelta(days=1):
        raise ValueError("acquisition time in the future")
    return dt


def parse_csv(text: str, source: str, now: datetime | None = None) -> ParseResult:
    """Validate and normalize a FIRMS CSV body. Malformed rows are counted and rejected, never repaired."""
    if source not in KNOWN_SOURCES:
        raise FirmsFormatError(f"Unsupported source {source!r}")
    now = now or datetime.now(timezone.utc)
    text = text.lstrip("\ufeff")
    first = text.strip().splitlines()[0] if text.strip() else ""
    # FIRMS returns plain-text messages (e.g. invalid key) instead of CSV. A body counts as CSV only if its FIRST LINE, read as a CSV header, names a
    # `latitude` column; the column ORDER is irrelevant (a reordered but complete header must not break ingestion), and a sentence is never a header.
    header_cells = next(csv.reader([first]), []) if first else []
    if "latitude" not in [c.strip().lower() for c in header_cells]:
        raise FirmsFormatError(f"Response is not FIRMS CSV: {first[:120]!r}")
    reader = csv.DictReader(io.StringIO(text))
    names = reader.fieldnames or []
    if len(names) != len(set(names)):   # DictReader would silently keep the last of two same-named columns
        raise FirmsFormatError("CSV header has duplicate column names")
    missing = REQUIRED_COLUMNS - set(names)
    if missing:
        raise FirmsFormatError(f"CSV missing columns: {sorted(missing)}")
    rows: list[ParsedObservation] = []
    rejected, examples = 0, []
    for i, r in enumerate(reader, start=2):
        try:
            if None in r:
                raise ValueError("unexpected extra fields")
            lat = _num(r["latitude"], "latitude", required=True)
            lon = _num(r["longitude"], "longitude", required=True)
            assert lat is not None and lon is not None
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("coordinates out of range")
            dt = _timestamp(r["acq_date"], r["acq_time"], now)
            frp = _num(r["frp"], "frp")
            if frp is not None and frp < 0:
                raise ValueError("negative FRP")
            b4, b5 = _num(r.get("bright_ti4"), "bright_ti4"), _num(r.get("bright_ti5"), "bright_ti5")
            sat = (r["satellite"] or "").strip()
            if not _SAT_RE.match(sat):
                raise ValueError("invalid satellite")
            conf = (r["confidence"] or "").strip().lower() or None  # blank = legitimately missing
            if conf is not None and conf not in VIIRS_CONFIDENCE:
                raise ValueError(f"confidence {conf[:10]!r} not in l/n/h")
            dn = (r.get("daynight") or "").strip().upper() or None
            if dn is not None and dn not in DAYNIGHT:
                raise ValueError("daynight not D/N")
            rows.append(ParsedObservation(
                source=source, satellite=sat, instrument=(r.get("instrument") or "").strip() or None,
                acq_datetime_utc=dt.strftime("%Y-%m-%dT%H:%M:%SZ"), latitude=lat, longitude=lon,
                frp_mw=frp, confidence=conf, daynight=dn, bright_ti4=b4, bright_ti5=b5,
            ))
        except (ValueError, KeyError, TypeError) as exc:
            rejected += 1
            if len(examples) < 3:
                examples.append(f"line {i}: {str(exc)[:80]}")
    return ParseResult(rows, rejected, examples)


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Retry-After as delta-seconds or HTTP-date -> seconds (>=0), or None if absent/unparseable."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(int(value))
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - (now or datetime.now(timezone.utc))).total_seconds())
    except (TypeError, ValueError):
        return None


class FirmsClient:
    def __init__(
        self, map_key: str, base_url: str, timeout: float = 30.0, max_retries: int = 3,
        transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep,
    ):
        self._key = map_key
        self._base = base_url.rstrip("/")
        self._retries = max_retries
        self._sleep = sleep
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._http.close()

    def fetch_csv(self, source: str, area: str, day_range: int, date: str | None = None) -> str:
        if not self._key:
            raise FirmsAuthError("FIRMS_MAP_KEY is not configured")
        if source not in KNOWN_SOURCES:
            raise FirmsError(f"Unsupported source {source!r}")
        if not 1 <= day_range <= 5:
            raise FirmsError("day_range must be 1..5")
        url = f"{self._base}/{self._key}/{source}/{area}/{day_range}" + (f"/{date}" if date else "")
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            wait = float(min(2 ** attempt, 30))  # exponential backoff: 1, 2, 4 ... capped at 30 s
            try:
                resp = self._http.get(url)
            except httpx.TransportError as exc:  # timeouts, connection errors
                last = FirmsTransientError(scrub(f"{type(exc).__name__}: {exc}", self._key))
            except Exception as exc:  # anything else: never retry, never leak the URL/key
                raise FirmsError(scrub(f"{type(exc).__name__}: {exc}", self._key)) from None
            else:
                if resp.status_code in (401, 403):
                    raise FirmsAuthError(f"FIRMS rejected the request (HTTP {resp.status_code})")
                if resp.status_code == 429 or resp.status_code >= 500:
                    ra = parse_retry_after(resp.headers.get("Retry-After"))
                    if ra is not None and ra > MAX_RETRY_AFTER_SECONDS:
                        raise FirmsRateLimitError(
                            f"FIRMS HTTP {resp.status_code}; asked to wait {int(ra)}s (> {MAX_RETRY_AFTER_SECONDS}s cap), not retrying now"
                        )
                    if ra is not None:
                        wait = max(wait, ra)  # honor server-requested delay
                    cls = FirmsRateLimitError if resp.status_code == 429 else FirmsTransientError
                    last = cls(f"FIRMS HTTP {resp.status_code}")
                elif resp.status_code != 200:
                    raise FirmsError(f"FIRMS HTTP {resp.status_code}: {scrub(resp.text[:120], self._key)}")
                else:
                    body = resp.text
                    low = body[:200].lower()
                    if "invalid" in low and "key" in low:
                        raise FirmsAuthError("FIRMS reports an invalid MAP_KEY")
                    return body
            if attempt < self._retries:
                self._sleep(wait)
        assert last is not None
        raise last
