import { useApi } from "../api/useApi";
import type { Summary } from "../api/types";
import type { ProvinceResp } from "../api/analyticsTypes";
import { useFilters } from "../filters/FilterContext";
import { formatAge } from "../format";
import { HBarList } from "./HBarList";

export function Headline({ observationAgeMinutes }: { observationAgeMinutes: number | null }) {
  const { query, filters } = useFilters();
  const summary = useApi<Summary>("/api/summary", query);
  const rawQuery = new URLSearchParams(query);
  rawQuery.delete("scope");
  const raw = useApi<Summary>("/api/summary", rawQuery.toString());
  const coverage = raw.status === "ready" ? raw.data.province_coverage : undefined;
  return (
    <section className="headline" aria-label="Detection overview" aria-live="polite">
      <p>{summary.status === "ready" ? <><strong className="headline-count" aria-label="Detection count">{summary.data.detections.toLocaleString("en-US")}</strong> detections</> : summary.status === "error" ? "Detection count unavailable" : "Loading detections…"}
        {` · ${filters.scope === "indonesia" ? "Indonesia (province polygons)" : "All areas"}`}
        {` · latest stored satellite observation: ${observationAgeMinutes == null ? "age unavailable" : `${formatAge(observationAgeMinutes)} old`}`}
        {` · ${coverage ? `${coverage.unmatched.toLocaleString("en-US")} outside polygons` : "outside-polygon count unavailable"}`}
        {!!coverage?.pending && ` · ${coverage.pending.toLocaleString("en-US")} pending attribution`}.</p>
      {summary.status === "ready" && summary.data.detections === 0 && <p>Select a longer time range or clear filters to see stored detections.</p>}
      <small>Satellite detections are not confirmed fires. Province polygons are approximate, not official boundaries.</small>
    </section>
  );
}

export function TopProvinces() {
  const { query } = useFilters();
  const ranking = useApi<ProvinceResp>("/api/regions/provinces", `${query}&limit=5`);
  return (
    <section className="panel top-provinces" aria-label="Top five provinces">
      <h2 className="panel-title">Top five provinces</h2>
      {ranking.status === "loading" && <p role="status">Loading provinces…</p>}
      {ranking.status === "error" && <p role="alert">Province ranking unavailable: {ranking.message}</p>}
      {ranking.status === "ready" && (ranking.data.boundary_status !== "ok"
        ? <p>Province attribution unavailable.</p>
        : !ranking.data.provinces.length ? <p>No attributed detections. Select a longer time range.</p>
        : <HBarList ariaLabel="Province detection ranking" items={ranking.data.provinces.map((p) => ({ key: p.province, label: p.province, value: p.detections, display: p.detections.toLocaleString("en-US") }))} />)}
      <p className="hint">Ranked by detections within approximate province polygons.</p>
    </section>
  );
}
