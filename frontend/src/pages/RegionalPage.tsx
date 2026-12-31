import { useState } from "react";
import { useApi } from "../api/useApi";
import type { GridResp, ProvinceResp } from "../api/analyticsTypes";
import { FilterBar } from "../components/FilterBar";
import { HBarList } from "../components/HBarList";
import { EmptyState, ErrorState, LoadingState } from "../components/States";
import { useFilters } from "../filters/FilterContext";
import { ScopeCoverageNotice, useUnscopedCoverage } from "../components/ScopeCoverageNotice";

const n = (v: number, d = 0) => v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const lat = (v: number) => `${Math.abs(v).toFixed(2)}°${v < 0 ? "S" : "N"}`;
const lon = (v: number) => `${Math.abs(v).toFixed(2)}°${v < 0 ? "W" : "E"}`;
export const cellLabel = (c: { lat_min: number; lat_max: number; lon_min: number; lon_max: number }) => `${lat(c.lat_min)}–${lat(c.lat_max)}, ${lon(c.lon_min)}–${lon(c.lon_max)}`;

function GridView() {
  const { query, reload } = useFilters();
  const [cell, setCell] = useState("0.5");
  const [rank, setRank] = useState<"detections" | "frp">("detections");
  const st = useApi<GridResp>("/api/regions/grid", `${query}&cell=${cell}&rank_by=${rank}&limit=15`);
  return (
    <>
      <div className="page-head"><p><strong>Grid-cell ranking, not provinces.</strong> Detections are grouped into fixed latitude/longitude cells. Use the Provinces tab for point-in-polygon province ranking when boundary data is loaded; this tab never claims a province.</p></div>
      <section className="panel" aria-label="Hotspot cells">
        <div className="table-bar">
          <h2 className="panel-title">Top hotspot cells</h2>
          <div className="grow">
            <label className="checkbox">Cell size
              <select value={cell} onChange={(e) => setCell(e.target.value)} style={{ minWidth: 90 }}>
                <option value="0.25">0.25°</option><option value="0.5">0.5°</option><option value="1">1°</option>
              </select>
            </label>
            <label className="checkbox">Rank by
              <select value={rank} onChange={(e) => setRank(e.target.value as "detections" | "frp")} style={{ minWidth: 150 }}>
                <option value="detections">Detections</option><option value="frp">Summed FRP (MW)</option>
              </select>
            </label>
          </div>
        </div>
        {st.status === "loading" && <LoadingState label="Loading cells…" />}
        {st.status === "error" && <ErrorState title="Could not load cells" onRetry={reload}>{st.message}</ErrorState>}
        {st.status === "ready" && st.data.cells.length === 0 && <EmptyState title="No detections for these filters" />}
        {st.status === "ready" && st.data.cells.length > 0 && (
          <>
            <HBarList ariaLabel={`Top cells by ${rank}`} items={st.data.cells.map((c) => ({
              key: `${c.lat_min}/${c.lon_min}`, label: `#${c.rank} ${cellLabel(c)}`, sub: `center ${lat(c.center_lat)}, ${lon(c.center_lon)}`,
              value: rank === "frp" ? c.frp_sum_mw : c.detections, display: rank === "frp" ? `${n(c.frp_sum_mw, 1)} MW` : n(c.detections) }))} />
            <p className="hint">Showing {st.data.cells.length} of {n(st.data.total_cells)} occupied {st.data.cell_degrees}° cells. Hover a label for the cell center.</p>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th scope="col">#</th><th scope="col">Cell (lat, lon)</th><th scope="col" className="r">Detections</th><th scope="col" className="r">High confidence</th><th scope="col" className="r">FRP sum (MW)</th></tr></thead>
                <tbody>{st.data.cells.map((c) => (<tr key={`${c.lat_min}/${c.lon_min}`}><td>{c.rank}</td><td>{cellLabel(c)}</td><td className="r">{n(c.detections)}</td><td className="r">{n(c.high_confidence)}</td><td className="r">{n(c.frp_sum_mw, 1)}</td></tr>))}</tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </>
  );
}

function ProvinceView() {
  const { query, reload, setFilters, filters } = useFilters();
  const rawCoverage = useUnscopedCoverage();
  const [rank, setRank] = useState<"detections" | "frp">("detections");
  const st = useApi<ProvinceResp>("/api/regions/provinces", `${query}&rank_by=${rank}&limit=40`);
  const pct = (a: number, t: number) => (t ? `${n((a / t) * 100, 1)}%` : "—");
  return (
    <>
      <div className="page-head"><p><strong>Province ranking from point-in-polygon attribution.</strong> A detection counts for a province only if its point lies inside that province's polygon. The boundaries are simplified, so coastal detections and offshore ones (including gas flares) can fall outside every polygon; those are reported as <em>outside polygons</em>, never forced into a province.</p></div>
      <section className="panel" aria-label="Province ranking">
        <div className="table-bar">
          <h2 className="panel-title">Top provinces</h2>
          <label className="checkbox">Rank by
            <select value={rank} onChange={(e) => setRank(e.target.value as "detections" | "frp")} style={{ minWidth: 150 }}>
              <option value="detections">Detections</option><option value="frp">Summed FRP (MW)</option>
            </select>
          </label>
        </div>
        {st.status === "loading" && <LoadingState label="Loading provinces…" />}
        {st.status === "error" && <ErrorState title="Could not load provinces" onRetry={reload}>{st.message}</ErrorState>}
        {st.status === "ready" && st.data.boundary_status !== "ok" && (
          <EmptyState title="Province boundaries are not loaded">
            Province attribution is {st.data.boundary_status}. Fetch a boundary file with <code>python -m scripts.fetch_boundaries --accept-terms</code> (read the provenance note in backend/data/boundaries/README.md), then restart the backend. The Grid cells view works without it.
          </EmptyState>
        )}
        {st.status === "ready" && st.data.boundary_status === "ok" && st.data.provinces.length === 0 && (
          <EmptyState title="No attributed detections for these filters">{filters.scope === "indonesia" ? <ScopeCoverageNotice state={rawCoverage} /> : st.data.coverage.unmatched ? `${n(st.data.coverage.unmatched)} detection(s) lie outside every province polygon.` : "Nothing is stored in this window."}</EmptyState>
        )}
        {st.status === "ready" && st.data.provinces.length > 0 && (
          <>
            <HBarList ariaLabel={`Top provinces by ${rank}`} items={st.data.provinces.slice(0, 15).map((p) => ({
              key: p.province, label: `#${p.rank} ${p.province}`, value: rank === "frp" ? p.frp_sum_mw : p.detections,
              display: rank === "frp" ? `${n(p.frp_sum_mw, 1)} MW` : `${n(p.detections)} · ${n(p.share_of_detections * 100, 1)}%` }))} />
            <p className="hint" role="status">
              {filters.scope === "indonesia" ? <>{n(st.data.coverage.attributed)} detections in province polygons; <ScopeCoverageNotice state={rawCoverage} /></> : <>
                {n(st.data.coverage.attributed)} of {n(st.data.coverage.total)} detections attributed ({pct(st.data.coverage.attributed, st.data.coverage.total)});{" "}
                {n(st.data.coverage.unmatched)} outside every polygon{st.data.coverage.pending ? `; ${n(st.data.coverage.pending)} not attributed yet` : ""}
              </>}. Boundaries: {st.data.boundary_version}.
            </p>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th scope="col">#</th><th scope="col">Province</th><th scope="col" className="r">Detections</th><th scope="col" className="r">High confidence</th><th scope="col" className="r">FRP sum (MW)</th><th scope="col"><span className="sr-only">Action</span></th></tr></thead>
                <tbody>{st.data.provinces.map((p) => (
                  <tr key={p.province}><td>{p.rank}</td><td>{p.province}</td><td className="r">{n(p.detections)}</td><td className="r">{n(p.high_confidence)}</td><td className="r">{n(p.frp_sum_mw, 1)}</td>
                    <td><button type="button" className="btn" onClick={() => setFilters({ province: p.province })} aria-label={`Filter dashboard to ${p.province}`}>Filter</button></td></tr>))}</tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </>
  );
}

export function RegionalPage() {
  const [view, setView] = useState<"provinces" | "grid">("provinces");
  return (
    <>
      <div className="table-bar">
        <div className="segmented" role="radiogroup" aria-label="Regional view">
          <button type="button" role="radio" aria-checked={view === "provinces"} className={view === "provinces" ? "seg seg-active txt" : "seg txt"} onClick={() => setView("provinces")}>Provinces</button>
          <button type="button" role="radio" aria-checked={view === "grid"} className={view === "grid" ? "seg seg-active txt" : "seg txt"} onClick={() => setView("grid")}>Grid cells</button>
        </div>
      </div>
      <FilterBar />
      {view === "provinces" ? <ProvinceView /> : <GridView />}
    </>
  );
}
