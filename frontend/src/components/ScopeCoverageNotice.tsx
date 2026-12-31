import { useApi, type ApiState } from "../api/useApi";
import type { Summary } from "../api/types";
import { useFilters } from "../filters/FilterContext";

/** Keep time, satellite, confidence and province filters; remove only the area scope. */
export function useUnscopedCoverage() {
  const { query } = useFilters();
  const rawQuery = new URLSearchParams(query);
  rawQuery.delete("scope");
  return useApi<Summary>("/api/summary", rawQuery.toString());
}

export function ScopeCoverageNotice({ state }: { state: ApiState<Summary> }) {
  const coverage = state.status === "ready" ? state.data.province_coverage : undefined;
  return <span>{coverage
    ? `${coverage.unmatched.toLocaleString("en-US")} outside polygons hidden by Indonesia scope${coverage.pending ? ` · ${coverage.pending.toLocaleString("en-US")} pending attribution also hidden` : ""}`
    : state.status === "loading" ? "Checking hidden outside-polygon count…" : "Hidden outside-polygon count unavailable"}</span>;
}
