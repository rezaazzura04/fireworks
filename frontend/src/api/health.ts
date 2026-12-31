import { useCallback, useEffect, useRef, useState } from "react";

export interface Health {
  api: { status: string };
  server_time_utc?: string;
  database: { status: string; observation_count: number };
  firms: {
    key_configured: boolean;
    last_attempt_status: "ok" | "partial" | "failed" | null;
    last_attempt_error: string | null;
    last_attempt_at: string | null;
    last_successful_ingest_at: string | null;
  };
  observations: {
    latest_acquisition_utc: string | null;
    age_minutes: number | null;
    freshness: "no_data" | "recent" | "stale";
    stale_after_minutes: number;
    delayed_after_minutes?: number;
  };
  sources?: SourceStatus[];
  ingest_protection?: { token_required: boolean; remote_allowed: boolean; min_interval_seconds: number };
  data_status: DataStatus;
  scheduler: SchedulerInfo;
  provinces?: { status: string; version: string | null; features: number; snap_km: number; repaired_geometries: number; rows_pending: boolean };
}

export type DataState = "fresh" | "delayed" | "stale" | "ingest_failed" | "never_ingested" | "degraded" | "no_data";
// Which products the overall result rests on (retired products never count). Optional: older backends do not send it.
export type SourceBasis = "no_sources_configured" | "all_retired" | "not_attempted" | "active_ok" | "active_partial" | "active_failed";
export interface DataStatus {
  state: DataState; ingest_failed: boolean; never_succeeded: boolean; observation_stale: boolean; observation_delayed?: boolean;
  ingest_overdue: boolean; last_success_age_minutes: number | null; source_basis?: SourceBasis;
}
export interface SchedulerInfo {
  enabled: boolean; running: boolean; interval_minutes: number; ticks: number;
  last_tick_at: string | null; last_result: string | null; last_error: string | null; note: string | null; next_tick_at?: string | null;
}
// lifecycle comes from OPERATOR configuration (SOURCE_RETIREMENTS), never from what NASA returns. Optional: older backends do not send it.
export type SourceLifecycle = "active" | "retiring" | "retired";
export interface SourceStatus {
  source: string; state: DataState; lifecycle?: SourceLifecycle; retire_at_utc?: string | null; latest_acquisition_utc: string | null; age_minutes: number | null;
  last_attempt_status: "ok" | "partial" | "failed" | null; last_attempt_at: string | null; last_success_at: string | null; last_error: string | null;
  last_rows: { fetched: number; inserted: number; rejected: number } | null;
}

export type HealthState =
  | { status: "loading" }
  | { status: "error"; message: string }
  // `pollError` = a later poll failed; `data` is the LAST GOOD response (fetchedAt = when we got it), so the UI can say so honestly.
  | { status: "ready"; data: Health; fetchedAt: number; pollError?: string; refreshing?: boolean };

export const POLL_MS = 15_000;

/**
 * Polls /api/health. Properties that matter for correctness:
 *  - at most ONE request in flight: the next poll is scheduled only after the previous one finished (no stacking);
 *  - a superseded response (manual refresh, newer poll) can never overwrite a newer one (request ids + abort);
 *  - timers and the in-flight request are cleaned up on unmount;
 *  - polling pauses while the tab is hidden and refreshes immediately when it becomes visible again;
 *  - a failed poll keeps the last good data and flags it, instead of blanking the dashboard or pretending it is current.
 */
export function useHealth(pollMs: number = POLL_MS) {
  const [state, setState] = useState<HealthState>({ status: "loading" });
  const alive = useRef(false);
  const reqId = useRef(0);
  const abort = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const loadRef = useRef<(manual: boolean) => Promise<void>>(async () => {});

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  loadRef.current = async (manual: boolean) => {
    clearTimer();
    abort.current?.abort();
    const ac = new AbortController();
    abort.current = ac;
    const id = ++reqId.current;
    if (manual) setState((s) => (s.status === "ready" ? { ...s, refreshing: true } : { status: "loading" }));
    try {
      const r = await fetch("/api/health", { signal: ac.signal });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const data = (await r.json()) as Health;
      if (!data || typeof data !== "object" || !("observations" in data)) throw new Error("Unexpected response from the server");
      if (id !== reqId.current || !alive.current) return;
      setState({ status: "ready", data, fetchedAt: Date.now() });
    } catch (e) {
      if (id !== reqId.current || !alive.current || (e instanceof Error && e.name === "AbortError")) return;
      const message = e instanceof Error ? e.message : "Backend unreachable";
      setState((s) => (s.status === "ready" ? { ...s, pollError: message, refreshing: false } : { status: "error", message }));
    } finally {
      if (id === reqId.current && alive.current && !document.hidden) timer.current = setTimeout(() => void loadRef.current(false), pollMs);
    }
  };

  useEffect(() => {
    alive.current = true;
    void loadRef.current(false);
    const onVisibility = () => {
      if (document.hidden) clearTimer();
      else void loadRef.current(false);
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      alive.current = false;
      document.removeEventListener("visibilitychange", onVisibility);
      abort.current?.abort();
      clearTimer();
    };
  }, [pollMs]);

  const refresh = useCallback(() => void loadRef.current(true), []);
  return { state, refresh };
}
