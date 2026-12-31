"""Data-status evaluation. Pure function so every branch is unit-testable.

STATE MACHINE (`state`, first matching rule wins; the booleans below always carry the full picture):
  1. ingest_failed   the last attempt failed (what is on screen is the last good data)
  2. never_ingested  no ingest has ever succeeded
  3. degraded        the last run succeeded for some products only
  4. no_data         ingest works but nothing is stored
  5. stale           newest acquisition older than STALE_AFTER_MINUTES
  6. delayed         newest acquisition older than DELAYED_AFTER_MINUTES (but not stale)
  7. fresh           otherwise
A product declared retired by the operator skips rules 1-3 (only the age of its stored data decides). Thresholds are configurable heuristics,
not scientifically validated limits. `source_basis` (see source_basis()) says WHICH products the run-level result is based on.


Four independent facts are kept apart and never conflated:
  * newest satellite ACQUISITION time (can lag because of overpass gaps, not a connectivity failure)
  * last SUCCESSFUL ingest
  * last ingest ATTEMPT (success or failure)
  * scheduler health (overdue = no successful ingest for > 2 intervals while the scheduler is enabled)
`state` is the single most actionable label; the booleans always carry the full picture."""
from __future__ import annotations

# Every value `state` can take, in precedence order (rule 1 first; `fresh` last). The frontend type and the docs are checked against this tuple.
STATES = ("ingest_failed", "never_ingested", "degraded", "no_data", "stale", "delayed", "fresh")
LIFECYCLES = ("active", "retiring", "retired")
SOURCE_BASES = ("no_sources_configured", "all_retired", "not_attempted", "active_ok", "active_partial", "active_failed")


def compute_data_status(*, last_attempt_status: str | None, last_success_age_min: int | None,
                        observation_age_min: int | None, stale_after_min: int,
                        scheduler_enabled: bool = False, interval_min: int = 15, delayed_after_min: int | None = None,
                        ingest_matters: bool = True) -> dict:
    """`ingest_matters=False` is for a product the operator declared retired: its failed/empty fetches must not read as an application fault,
    so only the age of its newest stored observation decides (no_data / fresh / delayed / stale)."""
    never_succeeded = last_success_age_min is None
    ingest_failed = last_attempt_status == "failed"
    observation_stale = observation_age_min is not None and observation_age_min > stale_after_min
    observation_delayed = bool(delayed_after_min is not None and observation_age_min is not None
                               and delayed_after_min < observation_age_min <= stale_after_min)
    overdue = bool(scheduler_enabled and not never_succeeded and last_success_age_min > 2 * interval_min)
    if not ingest_matters:
        state = "no_data" if observation_age_min is None else ("stale" if observation_stale else ("delayed" if observation_delayed else "fresh"))
    elif ingest_failed:
        state = "ingest_failed"          # last attempt failed (data on screen is the last good data)
    elif never_succeeded:
        state = "never_ingested"         # no successful ingest has ever completed
    elif last_attempt_status == "partial":
        state = "degraded"               # some sources failed in the last run
    elif observation_age_min is None:
        state = "no_data"                # ingest works but no observation stored
    elif observation_stale:
        state = "stale"                  # newest acquisition older than threshold (ingest itself may be fine)
    elif observation_delayed:
        state = "delayed"                # older than the delayed threshold but not yet stale
    else:
        state = "fresh"
    return {"state": state, "ingest_failed": ingest_failed, "never_succeeded": never_succeeded,
            "observation_stale": observation_stale, "observation_delayed": observation_delayed, "ingest_overdue": overdue,
            "last_success_age_minutes": last_success_age_min}


def source_lifecycle(retire_at, now) -> dict:
    """Operational life of one product, from OPERATOR configuration only (never inferred from what NASA returns).
    active   = no retirement declared (not a guarantee that NASA still serves it)
    retiring = a retirement moment is declared and still in the future
    retired  = that moment has passed"""
    if retire_at is None:
        return {"lifecycle": "active", "retire_at_utc": None}
    return {"lifecycle": "retired" if now >= retire_at else "retiring", "retire_at_utc": retire_at.strftime("%Y-%m-%dT%H:%M:%SZ")}


def source_basis(sources: list[dict]) -> str:
    """Which products the overall result rests on. `sources` = per-product dicts with `lifecycle` and `last_attempt_status`.
    no_sources_configured  nothing configured (config validation refuses this at startup, so a running server never reports it)
    all_retired            every configured product is declared retired: no product is relied upon, whatever the last fetches returned
    not_attempted          there are active products but none has been fetched yet
    active_ok              every active product's last attempt succeeded cleanly
    active_partial         some active products did not succeed cleanly: failed, never fetched, or answered over the rejected-row threshold (`partial`)
    active_failed          no active product's last attempt succeeded
    Retired products never change this value (their failures stay visible in their own row)."""
    if not sources:
        return "no_sources_configured"
    active = [s for s in sources if s["lifecycle"] != "retired"]
    if not active:
        return "all_retired"
    results = [s["last_attempt_status"] for s in active]
    if all(r is None for r in results):
        return "not_attempted"
    ok = sum(r == "ok" for r in results)
    if ok == len(active):
        return "active_ok"
    answered = sum(r in ("ok", "partial") for r in results)   # 'partial' = the product answered, but over the rejected-row threshold: it did not fail, it is not clean
    return "active_partial" if answered else "active_failed"
