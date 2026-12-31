import type { HealthState } from "../api/health";
import { ThemeSelector } from "../components/ThemeSelector";
import { useTheme } from "../theme/ThemeProvider";

export function SettingsPage({ health }: { health: HealthState }) {
  const { preference, resolved } = useTheme();
  return (
    <>
      <section className="panel"><h2 className="panel-title">Appearance</h2>
        <div className="table-bar"><ThemeSelector /><span className="hint">Selected: {preference}{preference === "system" ? ` (currently ${resolved})` : ""}. Saved in this browser.</span></div></section>
      <section className="panel"><h2 className="panel-title">Server configuration (read-only)</h2>
        {health.status === "ready" ? (
          <dl className="kv">
            <dt>FIRMS key configured</dt><dd>{health.data.firms.key_configured ? "Yes (server-side, never shown)" : "No"}</dd>
            <dt>Delayed after</dt><dd className="num">{health.data.observations.delayed_after_minutes ?? "—"} min</dd>
            <dt>Stale after</dt><dd className="num">{health.data.observations.stale_after_minutes} min</dd>
            <dt>Ingest endpoint</dt><dd>{health.data.ingest_protection ? `${health.data.ingest_protection.token_required ? "token required" : "local only, no token"}${health.data.ingest_protection.remote_allowed ? " · remote allowed" : ""} · min ${health.data.ingest_protection.min_interval_seconds}s between triggers` : "unknown"}</dd>
            <dt>Province boundaries</dt><dd>{health.data.provinces ? (health.data.provinces.status === "ok" ? `Loaded: ${health.data.provinces.features} provinces · ${health.data.provinces.version}${health.data.provinces.snap_km ? ` · snap ${health.data.provinces.snap_km} km` : " · strict point-in-polygon"}` : `Unavailable (${health.data.provinces.status})`) : "Unknown"}</dd>
            <dt>Auto-ingest</dt><dd>{health.data.scheduler.enabled ? `On, every ${health.data.scheduler.interval_minutes} min` : health.data.scheduler.note ?? "Off"}</dd>
          </dl>
        ) : <p className="hint">Backend not reachable, so server settings are unavailable.</p>}
        <p className="hint">These come from <code>backend/.env</code>. Edit that file and restart the backend to change them; the browser cannot change server settings.</p></section>
    </>
  );
}
