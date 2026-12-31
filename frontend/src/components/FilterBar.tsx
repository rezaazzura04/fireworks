import { useApi } from "../api/useApi";
import { useFilters } from "../filters/FilterContext";
import { CONFIDENCE_LABEL, RANGE_LABEL, wibToday, type Confidence, type Range } from "../filters/query";

export function FilterBar() {
  const { filters, setFilters, asOf, scopeUnavailable } = useFilters();
  const facets = useApi<{ satellites: string[]; provinces?: string[] }>("/api/facets", "");
  const sats = facets.status === "ready" ? facets.data.satellites : [];
  const provs = facets.status === "ready" ? facets.data.provinces ?? [] : [];
  const today = wibToday(asOf);
  const from = filters.from || today;
  const to = filters.to || from;
  return (
    <div className="filterbar" role="group" aria-label="Dashboard filters">
      <div className="segmented" role="group" aria-label="Area scope">
        <button type="button" className="seg" aria-pressed={filters.scope === "indonesia"} disabled={!!scopeUnavailable}
          onClick={() => setFilters({ scope: "indonesia" })}>Indonesia</button>
        <button type="button" className="seg" aria-pressed={filters.scope === "all"}
          onClick={() => setFilters({ scope: "all" })}>All areas</button>
      </div>
      {scopeUnavailable && <span role="status">Indonesia unavailable: {scopeUnavailable}</span>}
      <label>Time range
        <select value={filters.range} onChange={(e) => {
          const range = e.target.value as Range;
          setFilters(range === "custom" ? { range, from: filters.from || today, to: filters.to || filters.from || today } : { range });
        }}>
          {(Object.keys(RANGE_LABEL) as Range[]).map((r) => <option key={r} value={r}>{RANGE_LABEL[r]}</option>)}
        </select>
      </label>
      {filters.range === "custom" && (
        <>
          <label>From (WIB date)
            <input type="date" value={from} max={to} onChange={(e) => e.target.value && setFilters({ from: e.target.value })} />
          </label>
          <label>To (WIB date, inclusive)
            <input type="date" value={to} min={from} onChange={(e) => e.target.value && setFilters({ to: e.target.value })} />
          </label>
        </>
      )}
      {provs.length > 0 && (
        <label>Province
          <select value={filters.province} onChange={(e) => setFilters({ province: e.target.value })}>
            <option value="">All provinces</option>
            {provs.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </label>
      )}
      <label>Satellite (FIRMS code)
        <select value={filters.satellite} onChange={(e) => setFilters({ satellite: e.target.value })}>
          <option value="">All satellites</option>
          {sats.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </label>
      <label>Confidence
        <select value={filters.confidence} onChange={(e) => setFilters({ confidence: e.target.value as Confidence })}>
          <option value="">All confidence</option>
          {Object.entries(CONFIDENCE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
    </div>
  );
}
