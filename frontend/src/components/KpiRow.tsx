import { Crosshair, MapPin, Zap } from "lucide-react";
import { useApi } from "../api/useApi";
import type { Summary } from "../api/types";
import { useFilters } from "../filters/FilterContext";
import { KpiCard } from "./KpiCard";
import { ScopeCoverageNotice, useUnscopedCoverage } from "./ScopeCoverageNotice";
import type { ReactNode } from "react";

const n = (v: number, d = 0) => v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });

export function KpiRow() {
  const { query, filters } = useFilters();
  const s = useApi<Summary>("/api/summary", query);
  const rawCoverage = useUnscopedCoverage();
  const ready = s.status === "ready" ? s.data : null;
  const v = (f: (d: Summary) => string) => (ready ? f(ready) : s.status === "error" ? "Unavailable" : "…");
  const err = s.status === "error" ? "error" : undefined;
  const sub = (f: (d: Summary) => ReactNode) => (ready ? f(ready) : s.status === "error" ? s.message : "Loading");
  return (
    <div className="kpis">
      <KpiCard label="Total FRP (MW)" Icon={Zap} tone={err} hint="Sum of detected-pixel Fire Radiative Power in megawatts. Detections without an FRP value are excluded."
        value={v((d) => n(d.frp_sum_mw, 1))} sub={sub((d) => (d.frp_missing_count ? `${n(d.frp_missing_count)} detections without FRP excluded` : "All detections have FRP"))} />
      <KpiCard label="High confidence" Icon={Crosshair} tone={err} hint="Detections with VIIRS confidence class 'high' (h)."
        value={v((d) => n(d.high_confidence))} sub={sub((d) => (d.detections ? `${n((d.high_confidence / d.detections) * 100, 1)}% of detections` : "—"))} />
      <KpiCard label="Provinces affected" Icon={MapPin} tone={err} hint="Provinces containing at least one detection (point-in-polygon on simplified boundaries). Detections outside every polygon (offshore or coastal) are not counted. Unavailable when no boundary data is loaded."
        value={v((d) => (d.provinces_attributed == null ? "—" : n(d.provinces_attributed)))}
        sub={sub((d) => {
          if (filters.scope === "indonesia") return <>{n(d.detections)} detections in province polygons · <ScopeCoverageNotice state={rawCoverage} /></>;
          if (d.provinces_attributed == null) return d.provinces_unavailable_reason ?? "Unavailable";
          const c = d.province_coverage;
          if (!c) return "Point-in-polygon attribution";
          const tot = c.attributed + c.unmatched + c.pending;
          return `${tot ? `${n((c.attributed / tot) * 100, 1)}%` : "—"} of detections attributed${c.unmatched ? ` · ${n(c.unmatched)} outside polygons` : ""}${c.pending ? ` · ${n(c.pending)} pending` : ""}`;
        })} />
    </div>
  );
}
