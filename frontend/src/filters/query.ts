export type Range = "24h" | "3d" | "7d" | "30d" | "all" | "custom";
export type Confidence = "" | "l" | "n" | "h";
/** `from`/`to` are WIB calendar dates (YYYY-MM-DD), used only when range === "custom". */
export interface Filters { range: Range; satellite: string; confidence: Confidence; from: string; to: string; province: string; scope: "indonesia" | "all" }
export const RANGE_HOURS: Record<"24h" | "3d" | "7d" | "30d", number> = { "24h": 24, "3d": 72, "7d": 168, "30d": 720 };
export const RANGE_LABEL: Record<Range, string> = {
  "24h": "Last 24 hours", "3d": "Last 3 days", "7d": "Last 7 days", "30d": "Last 30 days", all: "All stored data", custom: "Custom dates (WIB)",
};
export const CONFIDENCE_LABEL: Record<string, string> = { l: "Low", n: "Nominal", h: "High" };
export const DEFAULT_FILTERS: Filters = { range: "3d", satellite: "", confidence: "", from: "", to: "", province: "", scope: "indonesia" };

const iso = (d: Date) => d.toISOString().replace(/\.\d{3}Z$/, "Z");
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const WIB_MS = 7 * 3_600_000;

/** Today's calendar date in WIB (UTC+7). */
export const wibToday = (d: Date = new Date()): string => new Date(d.getTime() + WIB_MS).toISOString().slice(0, 10);
const wibMidnight = (date: string): Date => new Date(`${date}T00:00:00+07:00`);

/** The ONE query string used by every request (KPIs, map, table, export) so numbers cannot diverge.
 *  Custom range: [from 00:00 WIB, day after `to` 00:00 WIB). Invalid/reversed input is clamped, never sent as-is. */
export function buildQuery(f: Filters, asOf: Date): string {
  const p = new URLSearchParams();
  if (f.range === "custom") {
    const from = DATE_RE.test(f.from) ? f.from : wibToday(asOf);
    let to = DATE_RE.test(f.to) ? f.to : from;
    if (to < from) to = from;
    p.set("start", iso(wibMidnight(from)));
    p.set("end", iso(new Date(wibMidnight(to).getTime() + 24 * 3_600_000)));
  } else if (f.range !== "all") {
    p.set("start", iso(new Date(asOf.getTime() - RANGE_HOURS[f.range] * 3_600_000)));
  }
  if (f.satellite) p.set("satellite", f.satellite);
  if (f.confidence) p.set("confidence", f.confidence);
  if (f.province) p.set("province", f.province);
  if (f.scope === "indonesia") p.set("scope", "indonesia");
  return p.toString();
}
