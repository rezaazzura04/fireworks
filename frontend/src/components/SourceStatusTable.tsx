import type { SourceBasis, SourceStatus } from "../api/health";
import { formatAge, formatStamp, liveAge } from "../format";
import { BASIS_NOTE, STATE_HELP, STATE_LABEL, STATE_TONE } from "../statusLabels";

/** One row per FIRMS product: its own state, newest observation (ticking age), last attempt and rows. */
export function SourceStatusTable({ sources, fetchedAt, now, basis }: { sources: SourceStatus[]; fetchedAt: number; now: number; basis?: SourceBasis }) {
  const note = basis ? BASIS_NOTE[basis] : undefined;
  return (
    <div className="table-wrap" aria-label="Status per product">
      {note && <p className="hint" role="note">{note}</p>}
      <table className="data">
        <thead><tr>
          <th scope="col">Product</th><th scope="col">State</th><th scope="col">Newest observation (WIB)</th>
          <th scope="col">Last attempt</th><th scope="col" className="r">Rows (fetched / new / rejected)</th><th scope="col">Last error</th>
        </tr></thead>
        <tbody>
          {sources.map((s) => (
            <tr key={s.source}>
              <td>
                {s.source}
                {s.lifecycle && s.lifecycle !== "active" && s.retire_at_utc && (
                  <div className="lifecycle-note" title="Declared by the operator in SOURCE_RETIREMENTS; the app still fetches this product and keeps any data it returns.">
                    {s.lifecycle === "retired" ? "Retired since" : "Retiring at"} {formatStamp(s.retire_at_utc, "WIB")}
                  </div>
                )}
              </td>
              <td><span className={`tone-${STATE_TONE[s.state]}`} title={STATE_HELP[s.state]}><span className="dot" aria-hidden="true" /> {STATE_LABEL[s.state]}</span></td>
              <td title={s.latest_acquisition_utc ? formatStamp(s.latest_acquisition_utc, "UTC") : undefined}>
                {s.latest_acquisition_utc ? `${formatStamp(s.latest_acquisition_utc, "WIB")} · ${formatAge(liveAge(s.age_minutes ?? 0, fetchedAt, now))} old` : "—"}
              </td>
              <td>{s.last_attempt_at ? `${s.last_attempt_status} · ${formatStamp(s.last_attempt_at, "WIB")}` : "never"}</td>
              <td className="r">{s.last_rows ? `${s.last_rows.fetched} / ${s.last_rows.inserted} / ${s.last_rows.rejected}` : "—"}</td>
              <td className="wrap" title={s.last_error ?? undefined}>{s.last_error ? s.last_error.slice(0, 90) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
