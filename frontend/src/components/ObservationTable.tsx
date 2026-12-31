import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from "lucide-react";
import { useRef, useState } from "react";
import { useApi } from "../api/useApi";
import { useFilters } from "../filters/FilterContext";
import { CONFIDENCE_LABEL } from "../filters/query";
import { formatShort } from "../format";
import { ExportControls } from "./ExportControls";
import { EmptyState, ErrorState, LoadingState } from "./States";

export interface Obs {
  source: string; satellite: string; instrument: string | null; acq_datetime_utc: string; acq_datetime_wib: string;
  latitude: number; longitude: number; frp_mw: number | null; confidence: string | null; daynight: string | null; province?: string | null;
}
interface Resp { total: number; limit: number; offset: number; items: Obs[]; meta: { export_max_rows: number } }
type SortKey = "time" | "lat" | "lon" | "frp" | "confidence" | "satellite";
const PAGE_SIZES = [25, 50, 100];

export function ObservationTable() {
  const { query, reload } = useFilters();
  const [sort, setSort] = useState<SortKey>("time");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [pageSize, setPageSize] = useState(25);
  // The page number is bound to the filter/sort signature: any change implicitly returns to page 1
  // without an extra request for a stale page.
  const sig = `${query}|${sort}|${order}|${pageSize}`;
  const [pg, setPg] = useState({ sig, page: 0 });
  const page = pg.sig === sig ? pg.page : 0;
  const setPage = (n: number) => setPg({ sig, page: n });

  const state = useApi<Resp>("/api/observations", `${query}&sort=${sort}&order=${order}&limit=${pageSize}&offset=${page * pageSize}`);
  const last = useRef<Resp | null>(null);
  if (state.status === "ready") last.current = state.data;
  const data = state.status === "error" ? null : last.current;
  const total = state.status === "ready" ? state.data.total : null;
  const pages = total != null ? Math.max(1, Math.ceil(total / pageSize)) : null;

  const toggle = (k: SortKey) => {
    if (k === sort) setOrder(order === "asc" ? "desc" : "asc");
    else { setSort(k); setOrder(k === "satellite" || k === "confidence" ? "asc" : "desc"); }
  };
  const Th = ({ k, children, right }: { k: SortKey; children: string; right?: boolean }) => (
    <th scope="col" className={right ? "r" : undefined} aria-sort={sort === k ? (order === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className="th-btn" onClick={() => toggle(k)}>
        {children}{sort === k && (order === "asc" ? <ArrowUp size={12} aria-hidden="true" /> : <ArrowDown size={12} aria-hidden="true" />)}
      </button>
    </th>
  );

  return (
    <section className="panel" aria-label="Observations table">
      <div className="table-bar">
        <div className="table-meta" role="status">
          {state.status === "loading" && "Loading…"}
          {state.status === "ready" && (total === 0 ? "0 detections" : `Showing ${(page * pageSize + 1).toLocaleString("en-US")}–${(page * pageSize + state.data.items.length).toLocaleString("en-US")} of ${total!.toLocaleString("en-US")} detections`)}
        </div>
        <ExportControls query={query} sort={sort} order={order} total={total} maxRows={data?.meta.export_max_rows ?? null} />
      </div>

      {state.status === "error" && <ErrorState title="Could not load observations" onRetry={reload}>{state.message}</ErrorState>}
      {state.status === "loading" && !data && <LoadingState label="Loading observations…" />}
      {state.status === "ready" && state.data.total === 0 && <EmptyState title="No observations match these filters">Widen the time range or clear the satellite/confidence filters.</EmptyState>}

      {data && data.items.length > 0 && state.status !== "error" && (
        <div className={state.status === "loading" ? "table-wrap dim" : "table-wrap"} aria-busy={state.status === "loading"}>
          <table className="data">
            <thead>
              <tr>
                <Th k="time">Acquired (UTC)</Th>
                <th scope="col">Acquired (WIB)</th>
                <Th k="lat" right>Latitude</Th>
                <Th k="lon" right>Longitude</Th>
                <Th k="frp" right>FRP (MW)</Th>
                <Th k="confidence">Confidence</Th>
                <Th k="satellite">Satellite</Th>
                <th scope="col">Product</th>
                <th scope="col" title="Point-in-polygon on simplified boundaries; blank = outside every polygon or not attributed">Province</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((o, i) => (
                <tr key={`${o.acq_datetime_utc}-${o.latitude}-${o.longitude}-${o.source}-${i}`}>
                  <td>{formatShort(o.acq_datetime_utc, "UTC")}</td>
                  <td>{formatShort(o.acq_datetime_utc, "WIB")}</td>
                  <td className="r">{o.latitude.toFixed(4)}</td>
                  <td className="r">{o.longitude.toFixed(4)}</td>
                  <td className="r">{o.frp_mw == null ? "—" : o.frp_mw.toLocaleString("en-US", { maximumFractionDigits: 2 })}</td>
                  <td>{o.confidence ? CONFIDENCE_LABEL[o.confidence] ?? o.confidence : "—"}</td>
                  <td>{o.satellite}</td>
                  <td>{o.source}</td>
                  <td>{o.province ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="pager">
        <label className="checkbox">Rows per page
          <select value={pageSize} onChange={(e) => setPageSize(Number(e.target.value))} style={{ minWidth: 70 }}>
            {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <span className="table-meta">{pages != null ? `Page ${(page + 1).toLocaleString("en-US")} of ${pages.toLocaleString("en-US")}` : ""}</span>
        <button type="button" className="btn btn-icon" aria-label="Previous page" disabled={page === 0 || state.status === "loading"} onClick={() => setPage(page - 1)}><ChevronLeft size={16} aria-hidden="true" /></button>
        <button type="button" className="btn btn-icon" aria-label="Next page" disabled={pages == null || page + 1 >= pages || state.status === "loading"} onClick={() => setPage(page + 1)}><ChevronRight size={16} aria-hidden="true" /></button>
      </div>
    </section>
  );
}
