const pad = (n: number) => String(n).padStart(2, "0");
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Format an ISO UTC string in UTC or WIB (UTC+7). Pure arithmetic, independent of the browser timezone. */
export function formatStamp(iso: string, zone: "UTC" | "WIB"): string {
  const d = new Date(iso);
  const t = new Date(d.getTime() + (zone === "WIB" ? 7 * 3600_000 : 0));
  return `${pad(t.getUTCDate())} ${MON[t.getUTCMonth()]} ${t.getUTCFullYear()} ${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())} ${zone}`;
}

export function formatAge(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  return h < 48 ? `${h} h ${minutes % 60} min` : `${Math.floor(h / 24)} days`;
}

/** Compact 'YYYY-MM-DD HH:MM' in UTC or WIB (table cells; the column header carries the zone label). */
export function formatShort(iso: string, zone: "UTC" | "WIB"): string {
  const t = new Date(new Date(iso).getTime() + (zone === "WIB" ? 7 * 3600_000 : 0));
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())} ${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}`;
}

/** WIB wall clock 'HH:MM:SS' for a timestamp in ms. */
export function formatClock(ms: number): string {
  const t = new Date(ms + 7 * 3600_000);
  return `${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}:${pad(t.getUTCSeconds())}`;
}

/** Whole minutes between an ISO timestamp and `nowMs` (never negative). */
export function ageMinutes(iso: string, nowMs: number): number {
  return Math.max(0, Math.floor((nowMs - Date.parse(iso)) / 60_000));
}

/** 'mm:ss' for a remaining duration in ms (clamped at 00:00); hours are folded into minutes. */
export function formatCountdown(remainingMs: number): string {
  const s = Math.max(0, Math.ceil(remainingMs / 1000));
  return `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
}

/** Age that keeps ticking between polls: the server's age at receipt + local time elapsed since receipt.
 *  Uses elapsed time only (not the browser clock against a server timestamp), so a wrong local clock cannot distort it. */
export function liveAge(ageAtReceiptMin: number, receivedAtMs: number, nowMs: number): number {
  return ageAtReceiptMin + Math.floor(Math.max(0, nowMs - receivedAtMs) / 60_000);
}
