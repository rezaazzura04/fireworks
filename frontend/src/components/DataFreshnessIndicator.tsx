import { formatAge, formatClock, formatStamp, liveAge } from "../format";
import type { HealthState } from "../api/health";
import { STATE_HELP, STATE_LABEL, STATE_TONE } from "../statusLabels";
import { useNow } from "../useNow";

/** Separate facts, never merged: backend reachability, overall data state, newest satellite observation (its age keeps
 *  ticking locally between polls), last successful ingest, and the time of the last ingest CHECK (attempt).
 *  Times are WIB; tooltips carry UTC. A running clock is NOT evidence of new data and is labelled as such elsewhere. */
export function DataFreshnessIndicator({ state, now }: { state: HealthState; now?: number }) {
  const tick = useNow(1000);
  const t = now ?? tick;
  if (state.status === "loading") return <div className="fresh" role="status">Checking backend…</div>;
  if (state.status === "error")
    return (
      <div className="fresh" role="alert">
        <Item label="Backend" value="Unreachable" tone="error" />
        <span className="fresh-note">{state.message}</span>
      </div>
    );
  const { firms, observations: o, database, data_status: ds } = state.data;
  const ingest = firms.last_successful_ingest_at;
  const check = firms.last_attempt_at;
  const age = o.age_minutes == null ? null : liveAge(o.age_minutes, state.fetchedAt, t);
  return (
    <div className="fresh">
      {state.pollError ? (
        <Item label="Backend" value={`Unreachable · last data ${formatClock(state.fetchedAt)} WIB`} tone="error" title={`Retrying automatically. ${state.pollError}`} />
      ) : (
        <Item label="Backend" value="Connected" tone="ok" />
      )}
      <Item label="Data" value={STATE_LABEL[ds.state]} tone={STATE_TONE[ds.state]} title={STATE_HELP[ds.state]} />
      <Item label="Last successful ingest" value={ingest ? formatStamp(ingest, "WIB") : "Never"} title={ingest ? formatStamp(ingest, "UTC") : undefined} />
      <Item
        label="Last ingest check"
        value={check ? `${formatStamp(check, "WIB")} · ${firms.last_attempt_status ?? "—"}` : "Never"}
        title={check ? `${formatStamp(check, "UTC")} — an attempt, not proof that new satellite data arrived` : undefined}
        tone={firms.last_attempt_status === "failed" ? "error" : "neutral"}
      />
      <Item
        label="Latest satellite observation"
        value={o.latest_acquisition_utc ? `${formatStamp(o.latest_acquisition_utc, "WIB")} · ${formatAge(age ?? 0)} old` : "No observations stored"}
        title={o.latest_acquisition_utc ? formatStamp(o.latest_acquisition_utc, "UTC") : undefined}
        tone={o.freshness === "stale" || ds.state === "delayed" ? "warn" : o.freshness === "recent" ? "ok" : "neutral"}
      />
      <span className="sr-only">{database.observation_count} observations stored</span>
    </div>
  );
}

function Item({ label, value, tone = "neutral", title }: { label: string; value: string; tone?: "ok" | "warn" | "error" | "neutral"; title?: string }) {
  return (
    <div className="fresh-item" title={title}>
      <span className="fresh-label">{label}</span>
      <span className={`fresh-value tone-${tone}`}>
        {tone !== "neutral" && <span className="dot" aria-hidden="true" />}
        {value}
      </span>
    </div>
  );
}
