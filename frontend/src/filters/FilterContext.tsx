import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { buildQuery, DEFAULT_FILTERS, type Filters } from "./query";
import { useApi } from "../api/useApi";
import type { Summary } from "../api/types";

interface Ctx { filters: Filters; query: string; asOf: Date; setFilters: (p: Partial<Filters>) => void; reload: () => void; scopeUnavailable: string | null }
const FilterContext = createContext<Ctx | null>(null);

export function FilterProvider({ children }: { children: ReactNode }) {
  const [selected, setAll] = useState<Filters>(DEFAULT_FILTERS);
  const [asOf, setAsOf] = useState(() => new Date());
  // This probe has no filters: an empty selected window does not imply missing boundaries.
  const availability = useApi<Summary>("/api/summary", `probe=${asOf.getTime()}`);
  const lastAvailability = useRef<Summary | null>(null);
  if (availability.status === "ready") lastAvailability.current = availability.data;
  const scopeUnavailable = lastAvailability.current?.provinces_attributed === null || lastAvailability.current?.detections_in_indonesia === null
    ? lastAvailability.current.provinces_unavailable_reason ?? "Province boundaries unavailable" : null;
  const filters = useMemo<Filters>(() => scopeUnavailable ? { ...selected, scope: "all" } : selected, [selected, scopeUnavailable]);
  const setFilters = useCallback((p: Partial<Filters>) => setAll((f) => ({ ...f, ...p })), []);
  const reload = useCallback(() => setAsOf(new Date()), []); // re-anchors the relative window and refetches
  const query = useMemo(() => buildQuery(filters, asOf), [filters, asOf]);
  const value = useMemo(() => ({ filters, query, asOf, setFilters, reload, scopeUnavailable }), [filters, query, asOf, setFilters, reload, scopeUnavailable]);
  return <FilterContext.Provider value={value}>{children}</FilterContext.Provider>;
}

export function useFilters(): Ctx {
  const c = useContext(FilterContext);
  if (!c) throw new Error("useFilters must be used inside FilterProvider");
  return c;
}
