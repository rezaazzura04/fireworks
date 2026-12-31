import { useState } from "react";
import { useApi } from "../api/useApi";
import type { Breakdown, TimeSeries } from "../api/analyticsTypes";
import { BarChart } from "../components/BarChart";
import { rolling7 } from "../components/charts";
import { FilterBar } from "../components/FilterBar";
import { HBarList } from "../components/HBarList";
import { EmptyState, ErrorState, LoadingState } from "../components/States";
import { useFilters } from "../filters/FilterContext";
import { CONFIDENCE_LABEL } from "../filters/query";
import { formatStamp } from "../format";

const n = (v: number, d = 0) => v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const BUCKETS = { day: "Daily", week: "Weekly", month: "Monthly" } as const;
type Bucket = keyof typeof BUCKETS;

export function AnalyticsPage() {
  const { query, reload } = useFilters();
  const [bucket, setBucket] = useState<Bucket>("day");
  const [metric, setMetric] = useState<"detections" | "frp">("detections");
  const ts = useApi<TimeSeries>("/api/analytics/timeseries", `${query}&bucket=${bucket}`);
  const bd = useApi<Breakdown>("/api/analytics/breakdown", query);

  const unit = metric === "detections" ? "detections" : "MW (summed FRP)";
  const series = ts.status === "ready" ? ts.data.points.map((p) => ({ bucket: p.bucket, value: metric === "detections" ? p.detections : p.frp_sum_mw, partial: p.partial })) : [];
  const avg = bucket === "day" && ts.status === "ready" ? rolling7(series) : undefined;
  const hasAvg = !!avg && avg.some((v) => v != null);

  return (
    <>
      <div className="page-head"><p>Aggregates of the stored VIIRS detections for the selected filters. Days are WIB (UTC+7). Detections are satellite detections, not fires or fire events.</p></div>
      <FilterBar />

      <section className="panel" aria-label="Activity trend">
        <div className="table-bar">
          <h2 className="panel-title">Fire activity trend</h2>
          <div className="grow">
            <div className="segmented" role="radiogroup" aria-label="Aggregation">
              {(Object.keys(BUCKETS) as Bucket[]).map((b) => (
                <button key={b} type="button" role="radio" aria-checked={bucket === b} className={bucket === b ? "seg seg-active txt" : "seg txt"} onClick={() => setBucket(b)}>{BUCKETS[b]}</button>
              ))}
            </div>
            <div className="segmented" role="radiogroup" aria-label="Metric">
              <button type="button" role="radio" aria-checked={metric === "detections"} className={metric === "detections" ? "seg seg-active txt" : "seg txt"} onClick={() => setMetric("detections")}>Detections</button>
              <button type="button" role="radio" aria-checked={metric === "frp"} className={metric === "frp" ? "seg seg-active txt" : "seg txt"} onClick={() => setMetric("frp")}>FRP (MW)</button>
            </div>
          </div>
        </div>
        {ts.status === "loading" && <LoadingState label="Loading trend…" />}
        {ts.status === "error" && <ErrorState title="Could not load the trend" onRetry={reload}>{ts.message}</ErrorState>}
        {ts.status === "ready" && ts.data.points.length === 0 && <EmptyState title="No detections for these filters">Nothing is stored in this window. Widen the time range.</EmptyState>}
        {ts.status === "ready" && ts.data.points.length > 0 && (
          <>
            <BarChart title={`${BUCKETS[bucket]} ${metric === "detections" ? "detections" : "summed FRP"}`} unit={unit} line={hasAvg ? avg : undefined} lineLabel="7-day average"
              points={series.map((s) => ({ label: s.bucket, value: s.value, partial: s.partial }))} />
            <ul className="chart-notes">
              {hasAvg && <li>Line: 7-day average (only where all 7 days have data).</li>}
              {series.some((s) => s.partial) && <li>Lighter dashed bars are partial periods (cut by the filter window or still in progress).</li>}
              {ts.data.points.length < 7 && <li>Only {ts.data.points.length} {BUCKETS[bucket].toLowerCase()} value(s) stored in this window; trends need more history (enable the scheduler and let it run).</li>}
              {ts.data.missing_buckets.length > 0 && <li>No stored observations on {ts.data.missing_buckets.length} day(s): {ts.data.missing_buckets.slice(0, 5).join(", ")}{ts.data.missing_buckets.length > 5 ? "…" : ""}. These are gaps in data, not zero detections.</li>}
              {metric === "frp" && ts.data.points.some((p) => p.frp_missing_count > 0) && <li>Detections without an FRP value are excluded from FRP sums.</li>}
            </ul>
          </>
        )}
      </section>

      <div className="grid-2 even">
        <section className="panel" aria-label="Confidence distribution">
          <h2 className="panel-title">Confidence distribution</h2>
          {bd.status === "loading" && <LoadingState />}
          {bd.status === "error" && <ErrorState title="Unavailable">{bd.message}</ErrorState>}
          {bd.status === "ready" && (bd.data.stats.detections === 0
            ? <EmptyState title="No detections for these filters" />
            : <HBarList ariaLabel="Detections by confidence class" items={bd.data.by_confidence.map((c) => ({
                key: c.confidence, label: CONFIDENCE_LABEL[c.confidence] ?? (c.confidence === "unknown" ? "Unknown (not reported)" : c.confidence), value: c.detections,
                display: `${n(c.detections)} · ${n((c.detections / bd.data.stats.detections) * 100, 1)}%` }))} />)}
        </section>
        <section className="panel" aria-label="Summary statistics">
          <h2 className="panel-title">Summary statistics</h2>
          {bd.status === "ready" && bd.data.stats.detections > 0 && (
            <dl className="kv">
              <dt>Detections</dt><dd className="num">{n(bd.data.stats.detections)}</dd>
              <dt>Days with data (WIB)</dt><dd className="num">{n(bd.data.stats.days_with_data)}</dd>
              <dt>Peak day</dt><dd className="num">{bd.data.stats.peak_day ? `${bd.data.stats.peak_day.day} · ${n(bd.data.stats.peak_day.detections)}` : "—"}</dd>
              <dt>FRP mean / median (MW)</dt><dd className="num">{bd.data.stats.frp_mean_mw == null ? "—" : `${n(bd.data.stats.frp_mean_mw, 1)} / ${n(bd.data.stats.frp_median_mw ?? 0, 1)}`}</dd>
              <dt>FRP p95 / max (MW)</dt><dd className="num">{bd.data.stats.frp_p95_mw == null ? "—" : `${n(bd.data.stats.frp_p95_mw, 1)} / ${n(bd.data.stats.frp_max_mw ?? 0, 1)}`}</dd>
              <dt>Without FRP value</dt><dd className="num">{n(bd.data.stats.detections - bd.data.stats.detections_with_frp)}</dd>
              <dt>Data span (UTC)</dt><dd>{bd.data.stats.first_acquisition_utc && bd.data.stats.last_acquisition_utc ? `${formatStamp(bd.data.stats.first_acquisition_utc, "UTC")} → ${formatStamp(bd.data.stats.last_acquisition_utc, "UTC")}` : "—"}</dd>
            </dl>
          )}
          {bd.status === "ready" && bd.data.stats.detections === 0 && <EmptyState title="No data" />}
        </section>
      </div>

      <section className="panel" aria-label="Satellite comparison">
        <h2 className="panel-title">Satellite comparison</h2>
        {bd.status === "ready" && bd.data.by_satellite.length > 0 && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th scope="col">Satellite (FIRMS code)</th><th scope="col" className="r">Detections</th><th scope="col" className="r">High confidence</th><th scope="col" className="r">FRP sum (MW)</th><th scope="col" className="r">FRP mean (MW)</th><th scope="col" className="r">FRP max (MW)</th></tr></thead>
              <tbody>{bd.data.by_satellite.map((s) => (
                <tr key={s.satellite}><td>{s.satellite}</td><td className="r">{n(s.detections)}</td><td className="r">{n(s.high_confidence)}</td><td className="r">{n(s.frp_sum_mw, 1)}</td>
                  <td className="r">{s.frp_mean_mw == null ? "—" : n(s.frp_mean_mw, 1)}</td><td className="r">{s.frp_max_mw == null ? "—" : n(s.frp_max_mw, 1)}</td></tr>))}</tbody>
            </table>
          </div>
        )}
        {bd.status === "ready" && bd.data.by_satellite.length === 0 && <EmptyState title="No detections for these filters" />}
        {bd.status === "loading" && <LoadingState />}
        <p className="hint">Differences between satellites reflect overpass times and sensor geometry as well as fire activity; do not read them as quality rankings.</p>
      </section>

      <section className="panel" aria-label="Seasonal pattern">
        <h2 className="panel-title">Seasonal pattern</h2>
        <EmptyState title="Needs about a year of history">Monthly and year-over-year comparison requires stored data from several months. Historical backfill is not implemented, so this stays empty rather than showing placeholders.</EmptyState>
      </section>
    </>
  );
}
