"""ONE definition of the dashboard filter state, shared by /observations, /summary and /points so that
KPIs, map points and tables are always computed from exactly the same WHERE clause."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import HTTPException, Query

FMT = "%Y-%m-%dT%H:%M:%SZ"
_SPACE_OFFSET = re.compile(r"^(.+T[\d:.]+) (\d{2}:\d{2})$")  # '+' decoded as space in an unencoded query string


def parse_ts_param(value: str, name: str) -> str:
    """ISO 8601 -> normalized UTC 'YYYY-MM-DDTHH:MM:SSZ'. Naive timestamps are interpreted as UTC.
    Sub-second precision is rejected (acquisition times have minute resolution)."""
    v = value.strip()
    m = _SPACE_OFFSET.match(v)
    if m:
        v = f"{m.group(1)}+{m.group(2)}"
    if v[-1:] in ("Z", "z"):
        v = v[:-1] + "+00:00"  # Python < 3.11 fromisoformat does not accept 'Z'
    try:
        dt = datetime.fromisoformat(v)
        dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise HTTPException(422, f"'{name}' must be an ISO 8601 timestamp, e.g. 2026-08-28T00:00:00Z") from None
    if dt.microsecond:
        raise HTTPException(422, f"'{name}': sub-second precision is not supported")
    if not 2000 <= dt.year <= 2100:
        raise HTTPException(422, f"'{name}' year out of supported range")
    return dt.strftime(FMT)


@dataclass(frozen=True)
class Filters:
    start: str | None = None  # inclusive, UTC
    end: str | None = None  # exclusive, UTC
    satellite: str | None = None
    confidence: str | None = None
    province: str | None = None
    scope: str | None = None

    def sql(self) -> tuple[str, list]:
        where, args = [], []
        for col, op, val in (("acq_datetime_utc", ">=", self.start), ("acq_datetime_utc", "<", self.end),
                             ("satellite", "=", self.satellite), ("confidence", "=", self.confidence), ("province", "=", self.province)):
            if val:
                where.append(f"{col} {op} ?")
                args.append(val)
        if self.scope == "indonesia":
            where.append("province IS NOT NULL")
        return (f"WHERE {' AND '.join(where)}" if where else ""), args

    def echo(self) -> dict:
        return {"start": self.start, "end": self.end, "satellite": self.satellite, "confidence": self.confidence, "province": self.province, "scope": self.scope}


def get_filters(
    start: str | None = Query(None, description="ISO 8601; inclusive; normalized to UTC"),
    end: str | None = Query(None, description="ISO 8601; exclusive; normalized to UTC"),
    satellite: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,16}$"),
    confidence: str | None = Query(None, pattern="^[lnh]$"),
    province: str | None = Query(None, pattern=r"^[A-Za-z .'-]{1,60}$"),
    scope: str | None = Query(None, pattern="^(indonesia|all)$"),
) -> Filters:
    s = parse_ts_param(start, "start") if start is not None else None
    e = parse_ts_param(end, "end") if end is not None else None
    if s and e and not s < e:
        raise HTTPException(422, "'start' must be earlier than 'end'")
    return Filters(s, e, satellite, confidence, province, scope)
