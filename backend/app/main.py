from __future__ import annotations

import sqlite3
import hmac
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterator

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from . import db
from .config import Settings, load_settings
from .firms_client import FirmsClient
from .filters import Filters, get_filters, parse_ts_param  # noqa: F401 (re-exported for tests)
from .ingest import IngestBusy, run_ingest
import logging

from . import analytics
from .boundaries import load_boundaries
from .exporter import stream_csv
from .provinces import attribute_pending, coverage
from .logging_setup import install_redaction
from .scheduler import IngestScheduler
from .clock import Clock, utcnow
from .status import compute_data_status, source_basis, source_lifecycle

log = logging.getLogger("ifi.api")
WIB = timezone(timedelta(hours=7))
SORTS = {"time": "acq_datetime_utc", "frp": "frp_mw", "lat": "latitude", "lon": "longitude",
         "satellite": "satellite", "confidence": "confidence"}
SORT_PATTERN = "^(time|frp|lat|lon|satellite|confidence)$"
NOTE = {"note": "Satellite detections (VIIRS 375 m), not confirmed fires; counts are not fire events."}
FMT = "%Y-%m-%dT%H:%M:%SZ"


def _parse_stored(ts: str) -> datetime:
    return datetime.strptime(ts, FMT).replace(tzinfo=timezone.utc)


def _hostname(host_header: str) -> str:
    h = host_header.strip().lower()
    if h.startswith("["):
        return h[1:].split("]")[0]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def create_app(
    settings: Settings | None = None,
    client_factory: Callable[[Settings], FirmsClient] | None = None,
    clock: Clock | None = None,
) -> FastAPI:
    settings = (settings or load_settings()).validate()
    clock = clock or utcnow   # injectable so time-dependent behaviour can be tested without waiting
    install_redaction(settings.map_key, settings.ingest_token)
    db.init_db(settings.db_file, settings.busy_timeout_ms)
    make_client = client_factory or (
        lambda s: FirmsClient(s.map_key, s.base_url, s.timeout_seconds, s.max_retries)
    )
    boundaries, boundary_status = load_boundaries(settings)
    if boundaries:  # additive, idempotent: attributes rows with a different/NULL province_ver (startup backfill)
        _c = db.connect(settings.db_file, settings.busy_timeout_ms)
        try:
            attribute_pending(_c, boundaries)
        finally:
            _c.close()
    scheduler: IngestScheduler | None = (
        IngestScheduler(settings, make_client, boundaries, clock=clock) if settings.scheduler_enabled and settings.key_configured else None)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if scheduler:
            scheduler.start()  # runs only in the server process (not in uvicorn's --reload supervisor)
        try:
            yield
        finally:
            if scheduler:
                scheduler.stop()

    app = FastAPI(title="FireWorks API", version="0.3.0", lifespan=lifespan,
                  description="FireWorks, Indonesia Fire Intelligence. See the Heat. Understand the Risk. Read API over stored NASA FIRMS VIIRS active-fire detections.")
    app.state.scheduler = scheduler
    app.state.boundaries = boundaries
    # CORS only tells browsers which sites may READ responses. It is NOT authentication.
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST"], allow_headers=["*"]
    )

    def get_conn() -> Iterator[sqlite3.Connection]:  # one connection per request
        conn = db.connect(settings.db_file, settings.busy_timeout_ms)
        try:
            yield conn
        finally:
            conn.close()

    @app.exception_handler(sqlite3.OperationalError)
    async def _db_busy(_: Request, exc: sqlite3.OperationalError):
        locked = "locked" in str(exc).lower() or "busy" in str(exc).lower()
        return JSONResponse({"detail": "Database busy, retry shortly" if locked else "Database error"},
                            status_code=503, headers={"Retry-After": "2"} if locked else None)

    @app.get("/api/health")
    def health(conn: sqlite3.Connection = Depends(get_conn)):
        with db.read_tx(conn):
            total = conn.execute("SELECT COUNT(*) c FROM observations").fetchone()["c"]
            latest_obs = conn.execute("SELECT MAX(acq_datetime_utc) m FROM observations").fetchone()["m"]
            last_attempt = conn.execute(
                "SELECT * FROM ingestion_runs WHERE status!='running' ORDER BY id DESC LIMIT 1").fetchone()
            last_ok = conn.execute(
                "SELECT finished_at FROM ingestion_runs WHERE status IN ('ok','partial') ORDER BY id DESC LIMIT 1").fetchone()
            running = conn.execute("SELECT 1 FROM ingestion_runs WHERE status='running' LIMIT 1").fetchone()
            pending = bool(boundaries and conn.execute("SELECT 1 FROM observations WHERE province_ver IS NULL LIMIT 1").fetchone())
            # Per-product rows are read in this SAME transaction: an ingest that commits mid-request must not make the response disagree with itself.
            src_raw = {src: (
                conn.execute("SELECT MAX(acq_datetime_utc) m FROM observations WHERE source=?", (src,)).fetchone()["m"],
                conn.execute("SELECT status, finished_at, error, rows_fetched, rows_inserted, rows_rejected FROM ingestion_source_runs WHERE source=? ORDER BY id DESC LIMIT 1", (src,)).fetchone(),
                conn.execute("SELECT finished_at FROM ingestion_source_runs WHERE source=? AND status IN ('ok','partial') ORDER BY id DESC LIMIT 1", (src,)).fetchone(),
            ) for src in settings.sources}
        obs_dt = _parse_stored(latest_obs) if latest_obs else None
        now = clock()   # ONE reading of "now" for every age, countdown and lifecycle decision in this response
        age = int((now - obs_dt).total_seconds() // 60) if obs_dt else None
        ok_at = _parse_stored(last_ok["finished_at"]) if last_ok and last_ok["finished_at"] else None
        success_age = int((now - ok_at).total_seconds() // 60) if ok_at else None
        data_status = compute_data_status(
            last_attempt_status=last_attempt["status"] if last_attempt else None, last_success_age_min=success_age,
            observation_age_min=age, stale_after_min=settings.stale_after_minutes,
            scheduler_enabled=scheduler is not None, interval_min=settings.ingest_interval_minutes,
            delayed_after_min=settings.delayed_after_minutes)
        sources_info = []
        for src in settings.sources:
            m, last, okrow = src_raw[src]
            lc = source_lifecycle(settings.retire_at(src), now)   # from operator config only; never inferred from what NASA returns
            s_obs = _parse_stored(m) if m else None
            s_age = int((now - s_obs).total_seconds() // 60) if s_obs else None
            s_ok = _parse_stored(okrow["finished_at"]) if okrow else None
            st_ = compute_data_status(last_attempt_status=last["status"] if last else None,
                                      last_success_age_min=int((now - s_ok).total_seconds() // 60) if s_ok else None,
                                      observation_age_min=s_age, stale_after_min=settings.stale_after_minutes,
                                      delayed_after_min=settings.delayed_after_minutes, ingest_matters=lc["lifecycle"] != "retired")
            sources_info.append({"source": src, "state": st_["state"], **lc, "latest_acquisition_utc": m, "age_minutes": s_age,
                                 "last_attempt_status": last["status"] if last else None, "last_attempt_at": last["finished_at"] if last else None,
                                 "last_success_at": okrow["finished_at"] if okrow else None, "last_error": last["error"] if last else None,
                                 "last_rows": ({"fetched": last["rows_fetched"], "inserted": last["rows_inserted"], "rejected": last["rows_rejected"]} if last else None)})
        data_status["source_basis"] = source_basis(sources_info)   # which products the overall result rests on (retired ones never count)
        sched = scheduler.status() if scheduler else {
            "enabled": False, "running": False, "interval_minutes": settings.ingest_interval_minutes, "ticks": 0,
            "last_tick_at": None, "last_result": None, "last_error": None,
            "note": "enabled but FIRMS_MAP_KEY missing" if settings.scheduler_enabled else "disabled (SCHEDULER_ENABLED=false)"}
        freshness = "no_data" if obs_dt is None else ("stale" if age > settings.stale_after_minutes else "recent")
        return {
            "api": {"status": "ok"},
            "server_time_utc": now.strftime(FMT),   # lets clients correct for a wrong local clock (ages, countdowns)
            "database": {"status": "ok", "observation_count": total},
            "firms": {
                "key_configured": settings.key_configured,
                # NASA is not probed on every health call; reachability = outcome of the last attempt.
                "ingest_running": bool(running),
                "last_attempt_status": last_attempt["status"] if last_attempt else None,
                "last_attempt_error": last_attempt["error"] if last_attempt else None,
                "last_attempt_at": last_attempt["finished_at"] if last_attempt else None,
                "last_successful_ingest_at": last_ok["finished_at"] if last_ok else None,
            },
            "observations": {
                "latest_acquisition_utc": latest_obs, "age_minutes": age, "freshness": freshness,
                "stale_after_minutes": settings.stale_after_minutes,
                "delayed_after_minutes": settings.delayed_after_minutes,
            },
            "sources": sources_info,
            "ingest_protection": {"token_required": bool(settings.ingest_token), "remote_allowed": settings.ingest_allow_remote,
                                  "min_interval_seconds": settings.ingest_min_interval_seconds},
            "data_status": data_status,
            "scheduler": sched,
            "provinces": {"status": boundary_status, "version": boundaries.version if boundaries else None,
                          "features": len(boundaries.names) if boundaries else 0, "snap_km": settings.province_snap_km,
                          "repaired_geometries": boundaries.repaired if boundaries else 0, "rows_pending": pending},
        }

    @app.get("/api/observations")
    def observations(
        f: Filters = Depends(get_filters),
        sort: str = Query("time", pattern=SORT_PATTERN),
        order: str = Query("desc", pattern="^(asc|desc)$"),
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        conn: sqlite3.Connection = Depends(get_conn),
    ):
        clause, args = f.sql()
        with db.read_tx(conn):
            total = conn.execute(f"SELECT COUNT(*) c FROM observations {clause}", args).fetchone()["c"]
            rows = conn.execute(
                f"""SELECT source, satellite, instrument, acq_datetime_utc, latitude, longitude, frp_mw,
                    confidence, daynight, province FROM observations {clause}
                    ORDER BY {SORTS[sort]} {order.upper()}, id DESC LIMIT ? OFFSET ?""",
                [*args, limit, offset]).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["acq_datetime_wib"] = _parse_stored(d["acq_datetime_utc"]).astimezone(WIB).strftime("%Y-%m-%dT%H:%M:%S+07:00")
            items.append(d)
        return {"total": total, "limit": limit, "offset": offset, "items": items, "filters": f.echo(), "meta": {**NOTE, "export_max_rows": settings.export_max_rows}}

    @app.get("/api/observations/export.csv")
    def export_csv(
        f: Filters = Depends(get_filters),
        sort: str = Query("time", pattern=SORT_PATTERN),
        order: str = Query("desc", pattern="^(asc|desc)$"),
        metadata: bool = Query(False, description="Prepend '#' metadata lines (not Excel-table friendly)"),
        conn: sqlite3.Connection = Depends(get_conn),
    ):
        """Streams the SAME filtered rows the table shows. Pinned to a max_id snapshot taken now."""
        clause, args = f.sql()
        snap = conn.execute("SELECT COALESCE(MAX(id),0) m FROM observations").fetchone()["m"]
        scoped = f"{clause} AND id <= ?" if clause else "WHERE id <= ?"
        total = conn.execute(f"SELECT COUNT(*) c FROM observations {scoped}", [*args, snap]).fetchone()["c"]
        if total > settings.export_max_rows:
            raise HTTPException(413, f"{total} rows exceed EXPORT_MAX_ROWS={settings.export_max_rows}; narrow the filters")
        parts = ["fire-observations", f"exported-{datetime.now(timezone.utc):%Y%m%d}"]
        if f.start: parts.append(f"from-{f.start[:10].replace('-', '')}")
        if f.end: parts.append(f"to-{f.end[:10].replace('-', '')}")
        if f.satellite: parts.append(f"sat-{f.satellite}")
        if f.confidence: parts.append(f"conf-{f.confidence}")
        headers = {"Content-Disposition": f'attachment; filename="{"_".join(parts)}.csv"',
                   "X-Export-Row-Count": str(total), "Cache-Control": "no-store"}
        return StreamingResponse(
            stream_csv(settings.db_file, settings.busy_timeout_ms, clause, args,
                       f"{SORTS[sort]} {order.upper()}, id DESC", snap, total, f.echo(), metadata),
            media_type="text/csv; charset=utf-8", headers=headers)

    @app.get("/api/summary")
    def summary(f: Filters = Depends(get_filters), conn: sqlite3.Connection = Depends(get_conn)):
        """KPI aggregates for the filtered window. Same WHERE clause as /observations and /points."""
        clause, args = f.sql()
        r = conn.execute(   # one pass over the filtered rows: KPIs and province coverage together
            f"""SELECT COUNT(*) total, COALESCE(SUM(confidence='h'),0) high, COALESCE(SUM(frp_mw),0) frp,
                COALESCE(SUM(frp_mw IS NULL),0) frp_missing, MIN(acq_datetime_utc) oldest, MAX(acq_datetime_utc) newest,
                COUNT(DISTINCT province) provs, COALESCE(SUM(province IS NOT NULL),0) attributed,
                COALESCE(SUM(province IS NULL AND province_ver IS NOT NULL),0) unmatched, COALESCE(SUM(province_ver IS NULL),0) pending
                FROM observations {clause}""", args).fetchone()
        cov = {"provinces": r["provs"], "attributed": r["attributed"], "unmatched": r["unmatched"], "pending": r["pending"], "total": r["total"]}
        usable = cov["attributed"] + cov["unmatched"] > 0  # at least one row has actually been through attribution
        if usable:
            reason = None
        elif boundary_status != "ok":
            reason = f"administrative boundaries not loaded (province attribution {boundary_status})"
        else:
            reason = "no detections for these filters" if cov["total"] == 0 else "detections not attributed to provinces yet"
        return {
            "filters": f.echo(), "detections": r["total"], "high_confidence": r["high"],
            "frp_sum_mw": round(r["frp"], 3), "frp_missing_count": r["frp_missing"],
            "detections_in_indonesia": r["attributed"] if boundary_status == "ok" else None,
            "oldest_acquisition_utc": r["oldest"], "newest_acquisition_utc": r["newest"],
            "provinces_attributed": cov["provinces"] if usable else None, "provinces_unavailable_reason": reason,
            "province_coverage": {k: cov[k] for k in ("attributed", "unmatched", "pending")},
            "meta": NOTE,
        }

    @app.get("/api/points")
    def points(f: Filters = Depends(get_filters), limit: int = Query(20000, ge=1, le=50000),
               conn: sqlite3.Connection = Depends(get_conn)):
        """GeoJSON hotspot points at their recorded coordinates. If more rows match than `limit`,
        the highest-FRP detections are returned and `truncated` is true (never silently)."""
        clause, args = f.sql()
        with db.read_tx(conn):
            total = conn.execute(f"SELECT COUNT(*) c FROM observations {clause}", args).fetchone()["c"]
            rows = conn.execute(
                f"""SELECT acq_datetime_utc, latitude, longitude, frp_mw, confidence, satellite, instrument, source, province
                    FROM observations {clause} ORDER BY frp_mw IS NULL, frp_mw DESC, id DESC LIMIT ?""",
                [*args, limit]).fetchall()
        feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
                  "properties": {"time_utc": r["acq_datetime_utc"], "frp": r["frp_mw"], "confidence": r["confidence"],
                                 "satellite": r["satellite"], "instrument": r["instrument"], "source": r["source"], "province": r["province"]}}
                 for r in rows]
        return {"type": "FeatureCollection", "features": feats,
                "meta": {"total": total, "returned": len(feats), "truncated": total > len(feats), "limit": limit,
                         "filters": f.echo(), "note": NOTE["note"]}}

    @app.get("/api/analytics/timeseries")
    def analytics_timeseries(f: Filters = Depends(get_filters), bucket: str = Query("day", pattern="^(day|week|month)$"),
                             tz: str = Query("wib", pattern="^(wib|utc)$"), conn: sqlite3.Connection = Depends(get_conn)):
        with db.read_tx(conn):
            return {"filters": f.echo(), **analytics.timeseries(conn, f, bucket, tz)}

    @app.get("/api/analytics/breakdown")
    def analytics_breakdown(f: Filters = Depends(get_filters), tz: str = Query("wib", pattern="^(wib|utc)$"),
                            conn: sqlite3.Connection = Depends(get_conn)):
        with db.read_tx(conn):
            return {"filters": f.echo(), **analytics.breakdown(conn, f, tz)}

    @app.get("/api/regions/grid")
    def regions_grid(f: Filters = Depends(get_filters), cell: float = Query(0.5), rank_by: str = Query("detections", pattern="^(detections|frp)$"),
                     limit: int = Query(20, ge=1, le=500), conn: sqlite3.Connection = Depends(get_conn)):
        if cell not in analytics.GRID_CELLS:
            raise HTTPException(422, f"'cell' must be one of {list(analytics.GRID_CELLS)}")
        with db.read_tx(conn):
            return {"filters": f.echo(), **analytics.grid(conn, f, cell, rank_by, limit)}

    @app.get("/api/regions/provinces")
    def regions_provinces(f: Filters = Depends(get_filters), rank_by: str = Query("detections", pattern="^(detections|frp)$"),
                          limit: int = Query(40, ge=1, le=100), conn: sqlite3.Connection = Depends(get_conn)):
        """Province ranking from stored point-in-polygon attribution. Unattributed detections are reported, not hidden."""
        clause, args = f.sql()
        order = "frp DESC" if rank_by == "frp" else "n DESC"
        with db.read_tx(conn):
            rows = conn.execute(
                f"""SELECT province, COUNT(*) n, COALESCE(SUM(confidence='h'),0) high, COALESCE(SUM(frp_mw),0) frp
                    FROM observations {analytics._and(clause, 'province IS NOT NULL')} GROUP BY province ORDER BY {order}, n DESC, province LIMIT ?""",
                [*args, limit]).fetchall()
            cov = coverage(conn, clause, args)
        tot = cov["total"] or 1
        return {"filters": f.echo(), "rank_by": rank_by, "boundary_status": boundary_status,
                "boundary_version": boundaries.version if boundaries else None, "coverage": cov,
                "provinces": [{"rank": i + 1, "province": r["province"], "detections": r["n"], "high_confidence": r["high"],
                               "frp_sum_mw": round(r["frp"], 3), "share_of_detections": round(r["n"] / tot, 4)} for i, r in enumerate(rows)],
                "note": "Point-in-polygon on simplified boundaries; 'unmatched' = outside every polygon (offshore or coastal within simplification error)."}

    @app.get("/api/boundaries/provinces")
    def boundaries_geojson():
        if boundaries is None:
            raise HTTPException(404, f"province boundaries unavailable ({boundary_status})")
        # Valid-geometry document for the map; the source file (boundaries.raw) is kept unmodified for provenance.
        return Response(boundaries.geojson_bytes, media_type="application/geo+json",
                        headers={"Cache-Control": "public, max-age=3600", "X-Boundary-Version": boundaries.version,
                                 "X-Boundary-Source-SHA256": boundaries.sha256, "X-Boundary-Repaired-Features": str(boundaries.repaired)})

    @app.get("/api/facets")
    def facets(conn: sqlite3.Connection = Depends(get_conn)):
        return {"satellites": [r["satellite"] for r in conn.execute("SELECT DISTINCT satellite FROM observations ORDER BY 1")],
                "provinces": [r["province"] for r in conn.execute("SELECT DISTINCT province FROM observations WHERE province IS NOT NULL ORDER BY 1")]}

    rate_lock, last_ingest_at = threading.Lock(), [0.0]

    def require_ingest_access(request: Request) -> None:
        """Access control for POST /api/ingest.
        1) If INGEST_TOKEN is set, `Authorization: Bearer <token>` is REQUIRED (constant-time comparison); 401 otherwise.
        2) Unless INGEST_ALLOW_REMOTE=true (which itself requires a token), the request must look like a direct loopback
           call (peer address, no proxy headers, Host). 3) A foreign Origin is always refused (cross-site POSTs).
        CORS is not authentication. The token is never part of any response, log line or frontend code."""
        h = request.headers
        client = request.client.host if request.client else None
        if settings.ingest_token:
            scheme, _, supplied = (h.get("authorization") or "").partition(" ")
            ok = scheme.lower() == "bearer" and hmac.compare_digest(supplied.strip().encode(), settings.ingest_token.encode())
            if not ok:
                log.warning("ingest rejected: missing/invalid bearer token (peer %s)", client)
                raise HTTPException(401, "Valid ingest token required", headers={"WWW-Authenticate": "Bearer"})
        if not settings.ingest_allow_remote:
            if client not in settings.ingest_allowed_clients:
                raise HTTPException(403, "Ingestion is restricted to local development")
            if any(k in h for k in ("x-forwarded-for", "forwarded", "x-real-ip")):
                raise HTTPException(403, "Ingestion refuses proxied requests")
            if _hostname(h.get("host", "")) not in settings.allowed_hosts:
                raise HTTPException(403, "Unexpected Host header")
        origin = h.get("origin")
        if origin and origin not in settings.cors_origins:  # blocks cross-site POSTs from other web pages
            raise HTTPException(403, "Origin not allowed")

    @app.post("/api/ingest")
    def ingest(_: None = Depends(require_ingest_access), conn: sqlite3.Connection = Depends(get_conn)):
        if not settings.key_configured:
            raise HTTPException(503, "FIRMS_MAP_KEY is not configured on the server (see backend/.env)")
        with rate_lock:  # spacing between accepted manual triggers (the scheduler and the CLI are not affected)
            mine = time.monotonic()
            wait = settings.ingest_min_interval_seconds - (mine - last_ingest_at[0])
            if last_ingest_at[0] and wait > 0:
                raise HTTPException(429, f"Ingest was triggered recently; retry in {int(wait) + 1}s", headers={"Retry-After": str(int(wait) + 1)})
            previous, last_ingest_at[0] = last_ingest_at[0], mine   # reserved while holding the lock: two simultaneous callers cannot both pass
        client = make_client(settings)
        try:
            return run_ingest(conn, client, settings, trigger="manual", boundaries=boundaries, clock=clock)
        except IngestBusy as exc:
            with rate_lock:  # refused as busy = nothing was requested from NASA, so it must not use up the window
                if last_ingest_at[0] == mine:
                    last_ingest_at[0] = previous
            raise HTTPException(409, str(exc)) from None
        finally:
            client.close()

    return app


def get_app() -> FastAPI:  # uvicorn app.main:get_app --factory
    return create_app()
