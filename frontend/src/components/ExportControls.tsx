import { Download } from "lucide-react";
import { useState } from "react";

/** Plain link to the backend stream: the browser downloads straight to disk; the data never enters JS memory.
 *  Uses the SAME filter query + sort as the table, so the file matches what is on screen. */
export function ExportControls({ query, sort, order, total, maxRows }: { query: string; sort: string; order: string; total: number | null; maxRows: number | null }) {
  const [meta, setMeta] = useState(false);
  const tooBig = total != null && maxRows != null && total > maxRows;
  const disabled = total == null || total === 0 || tooBig;
  const href = `/api/observations/export.csv?${query}&sort=${sort}&order=${order}${meta ? "&metadata=true" : ""}`;
  const why = total === 0 ? "Nothing to export for these filters." : tooBig ? `Too many rows (${total!.toLocaleString("en-US")} > ${maxRows!.toLocaleString("en-US")}). Narrow the filters.` : total == null ? "Waiting for data…" : "";
  return (
    <div className="grow">
      <label className="checkbox">
        <input type="checkbox" checked={meta} onChange={(e) => setMeta(e.target.checked)} />
        Add metadata lines (#…) <span className="hint">not Excel-table friendly</span>
      </label>
      <a className="btn" role="link" aria-disabled={disabled} {...(disabled ? { tabIndex: -1 } : { href })} data-testid="export-csv">
        <Download size={15} aria-hidden="true" /> Export CSV
      </a>
      {why && <span className="hint" role="status">{why}</span>}
    </div>
  );
}
