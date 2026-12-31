import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { useHealth } from "../api/health";
import { EmptyState, ErrorState, LoadingState } from "./States";
import { HeaderToolbar } from "./HeaderToolbar";
import { Headline, TopProvinces } from "./Headline";
import { KpiRow } from "./KpiRow";
import { FilterBar } from "./FilterBar";
import { MapPanel } from "./MapPanel";
import { DataPage } from "./DataPage";
import { AnalyticsPage } from "../pages/AnalyticsPage";
import { RegionalPage } from "../pages/RegionalPage";
import { MapPage } from "../pages/MapPage";
import { AboutPage } from "../pages/AboutPage";
import { SettingsPage } from "../pages/SettingsPage";
import { STATE_HELP, STATE_LABEL } from "../statusLabels";
import { SourceStatusTable } from "./SourceStatusTable";
import { formatClock, formatCountdown, formatStamp, liveAge } from "../format";
import { useNow } from "../useNow";
import { useFilters } from "../filters/FilterContext";
import { MethodologyNotice } from "./MethodologyNotice";
import { Logo, NAV, SidebarFooter, SidebarNavigation, type PageId } from "./SidebarNavigation";

export function AppShell() {
  const [page, setPage] = useState<PageId>("dashboard");
  const [open, setOpen] = useState(false);
  const { state, refresh } = useHealth();
  const { reload } = useFilters();
  const latest = state.status === "ready" ? state.data.observations.latest_acquisition_utc : null;
  const now = useNow(1000);
  // Refetch the heavy data (KPIs, map, tables, charts) ONLY when the stored data actually changed; a health poll alone never does.
  const dataKey = state.status === "ready" ? `${state.data.database.observation_count}|${state.data.observations.latest_acquisition_utc ?? ""}` : null;
  const prevKey = useRef<string | null>(null);
  useEffect(() => {
    if (dataKey === null) return;
    if (prevKey.current !== null && prevKey.current !== dataKey) reload();
    prevKey.current = dataKey;
  }, [dataKey, reload]);
  const title = NAV.find((n) => n.id === page)!.label;
  const go = (p: PageId) => { setPage(p); setOpen(false); };

  return (
    <div className="shell">
      <aside className={open ? "sidebar sidebar-open" : "sidebar"}>
        <button type="button" className="btn btn-icon side-close" aria-label="Close navigation" onClick={() => setOpen(false)}>
          <X size={18} aria-hidden="true" />
        </button>
        <Logo />
        <SidebarNavigation page={page} onNavigate={go} />
        <SidebarFooter />
      </aside>
      {open && <div className="scrim" onClick={() => setOpen(false)} aria-hidden="true" />}
      <div className="main-col">
        <HeaderToolbar title={title} health={state} onRefresh={() => { refresh(); reload(); }} onMenu={() => setOpen(true)} />
        <main className="content">
          {page === "data" ? (
            <DataPage />
          ) : page === "analytics" ? (
            <AnalyticsPage />
          ) : page === "regional" ? (
            <RegionalPage />
          ) : page === "map" ? (
            <MapPage latestObservationUtc={latest} />
          ) : page === "about" ? (
            <AboutPage />
          ) : page === "settings" ? (
            <SettingsPage health={state} />
          ) : (
            <>
              <FilterBar />
              <Headline observationAgeMinutes={state.status === "ready" && state.data.observations.age_minutes != null
                ? liveAge(state.data.observations.age_minutes, state.fetchedAt, now) : null} />
              <div className="dashboard-map-grid">
                <MapPanel latestObservationUtc={latest} tall />
                <TopProvinces />
              </div>
              <KpiRow />
              <div className="dashboard-status">
                <section className="panel" aria-label="Data status">
                  <h2 className="panel-title">Data status</h2>
                  {state.status === "loading" && <LoadingState label="Contacting backend…" />}
                  {state.status === "error" && (
                    <ErrorState title="Backend unreachable" onRetry={refresh}>Start the API (see README) then retry. {state.message}</ErrorState>
                  )}
                  {state.status === "ready" && (
                    <dl className="kv">
                      <dt>Stored observations</dt><dd className="num">{state.data.database.observation_count.toLocaleString("en-US")}</dd>
                      <dt>FIRMS key configured</dt><dd>{state.data.firms.key_configured ? "Yes (server-side)" : "No — set FIRMS_MAP_KEY in backend/.env"}</dd>
                      <dt>Data status</dt><dd title={STATE_HELP[state.data.data_status.state]}>{STATE_LABEL[state.data.data_status.state]}</dd>
                      <dt>Auto-ingest</dt><dd>{state.data.scheduler.enabled ? `Every ${state.data.scheduler.interval_minutes} min · last: ${state.data.scheduler.last_result ?? "not run yet"}${state.data.data_status.ingest_overdue ? " · OVERDUE" : ""}` : state.data.scheduler.note ?? "Off"}</dd>
                      {state.data.scheduler.enabled && state.data.scheduler.next_tick_at && (() => {
                        const skew = state.data.server_time_utc ? Date.parse(state.data.server_time_utc) - state.fetchedAt : 0;   // corrects a wrong local clock
                        const rem = Date.parse(state.data.scheduler.next_tick_at) - (now + skew);
                        return (<><dt>Next auto-ingest</dt><dd className="num" title={formatStamp(state.data.scheduler.next_tick_at, "UTC")}>{rem > 0 ? `in ${formatCountdown(rem)}` : "due now"} · {formatClock(Date.parse(state.data.scheduler.next_tick_at) - skew)} WIB</dd></>);
                      })()}
                      <dt>Last ingest attempt</dt><dd>{state.data.firms.last_attempt_status ?? "None yet"}</dd>
                      {state.data.firms.last_attempt_error && (<><dt>Last error</dt><dd className="wrap">{state.data.firms.last_attempt_error}</dd></>)}
                    </dl>
                  )}
                  {state.status === "ready" && state.data.sources && state.data.sources.length > 0 && (
                    <><h3 className="panel-title">Status per product</h3><SourceStatusTable sources={state.data.sources} fetchedAt={state.fetchedAt} now={now} basis={state.data.data_status.source_basis} /></>
                  )}
                  <MethodologyNotice />
                </section>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
