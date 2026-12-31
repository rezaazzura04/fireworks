"""One injectable notion of "now".

Production uses the real UTC clock. Tests pass a fake so that time-dependent behaviour (a retirement moment, fresh -> delayed -> stale)
is exercised deterministically instead of by waiting. Only decisions that depend on the CURRENT time use it; stored timestamps are
still written with the real clock (they describe when something really happened)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
