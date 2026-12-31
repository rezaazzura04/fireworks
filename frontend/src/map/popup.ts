import { formatStamp } from "../format";
import { CONFIDENCE_LABEL } from "../filters/query";
import type { PointProps } from "../api/types";

/** Builds popup DOM with textContent only (no innerHTML). Shows only fields actually present. */
export function buildPopup(p: Partial<PointProps>, lon: number, lat: number): HTMLElement {
  const root = document.createElement("div");
  root.className = "popup";
  const rows: [string, string][] = [];
  if (p.time_utc) {
    rows.push(["Acquired (UTC)", formatStamp(p.time_utc, "UTC")], ["Acquired (WIB)", formatStamp(p.time_utc, "WIB")]);
  }
  rows.push(["Lat, Lon", `${lat.toFixed(4)}, ${lon.toFixed(4)}`]);
  if (p.province) rows.push(["Province", p.province]);
  if (p.frp != null) rows.push(["FRP", `${p.frp.toLocaleString("en-US", { maximumFractionDigits: 2 })} MW`]);
  if (p.confidence) rows.push(["Confidence", CONFIDENCE_LABEL[p.confidence] ?? p.confidence]);
  if (p.satellite) rows.push(["Satellite", p.satellite]);
  if (p.instrument) rows.push(["Instrument", p.instrument]);
  if (p.source) rows.push(["Product", p.source]);
  const dl = document.createElement("dl");
  for (const [k, v] of rows) {
    const dt = document.createElement("dt"); dt.textContent = k;
    const dd = document.createElement("dd"); dd.textContent = v;
    dl.append(dt, dd);
  }
  const note = document.createElement("p");
  note.className = "popup-note";
  note.textContent = "Satellite detection point, not a verified fire perimeter.";
  root.append(dl, note);
  return root;
}
