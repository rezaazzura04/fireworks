import { useState } from "react";
import { niceTicks } from "./charts";

export interface BarPoint { label: string; value: number; partial?: boolean }
const W = 640, M = { l: 52, r: 12, t: 12, b: 30 };

/** Theme-aware SVG bar chart (colors are CSS variables). Optional overlay line (null = no data, gap). */
export function BarChart({ points, unit, title, line, lineLabel, height = 220, format = (v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 1 }) }:
  { points: BarPoint[]; unit: string; title: string; line?: (number | null)[]; lineLabel?: string; height?: number; format?: (v: number) => string }) {
  const [hot, setHot] = useState<number | null>(null);
  if (points.length === 0) return null;
  const iw = W - M.l - M.r, ih = height - M.t - M.b;
  const maxV = Math.max(...points.map((p) => p.value), ...(line ?? []).filter((v): v is number => v != null));
  const ticks = niceTicks(maxV);
  const top = ticks[ticks.length - 1];
  const slot = iw / points.length, bw = Math.max(2, Math.min(40, slot * 0.7));
  const x = (i: number) => M.l + slot * i + slot / 2;
  const y = (v: number) => M.t + ih - (v / top) * ih;
  const every = Math.ceil(points.length / 8);
  const peak = points.reduce((a, p) => (p.value > a.value ? p : a), points[0]);
  const segs: string[] = [];
  let cur: string[] = [];
  (line ?? []).forEach((v, i) => { if (v == null) { if (cur.length) segs.push(cur.join(" ")); cur = []; } else cur.push(`${x(i)},${y(v)}`); });
  if (cur.length) segs.push(cur.join(" "));

  return (
    <svg viewBox={`0 0 ${W} ${height}`} width="100%" role="group" className="chart"
      aria-label={`${title}: ${points.length} values from ${points[0].label} to ${points[points.length - 1].label}; peak ${format(peak.value)} ${unit} on ${peak.label}`}>
      {ticks.map((tv) => (
        <g key={tv}>
          <line x1={M.l} x2={W - M.r} y1={y(tv)} y2={y(tv)} stroke="var(--border)" strokeWidth="1" />
          <text x={M.l - 6} y={y(tv) + 4} textAnchor="end" fontSize="11" fill="var(--text-2)">{tv.toLocaleString("en-US")}</text>
        </g>
      ))}
      {points.map((p, i) => (
        <g key={p.label}>
          <rect x={x(i) - bw / 2} y={y(p.value)} width={bw} height={Math.max(0, M.t + ih - y(p.value))} rx="1.5"
            fill={p.partial ? "var(--accent-2)" : "var(--accent)"} fillOpacity={p.partial ? 0.6 : 1} stroke={p.partial ? "var(--accent)" : "none"} strokeDasharray={p.partial ? "3 2" : undefined}
            tabIndex={0} role="img" aria-label={`${p.label}: ${format(p.value)} ${unit}${p.partial ? " (partial period)" : ""}`}
            onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(null)} onFocus={() => setHot(i)} onBlur={() => setHot(null)} />
          {i % every === 0 && <text x={x(i)} y={height - 10} textAnchor="middle" fontSize="11" fill="var(--text-2)">{p.label.length > 7 ? p.label.slice(5) : p.label}</text>}
        </g>
      ))}
      {segs.map((s, i) => <polyline key={i} points={s} fill="none" stroke="var(--text)" strokeWidth="1.75" aria-label={lineLabel} />)}
      <text x={12} y={M.t + ih / 2} fontSize="11" fill="var(--text-2)" transform={`rotate(-90 12 ${M.t + ih / 2})`} textAnchor="middle">{unit}</text>
      {hot != null && (() => {
        const p = points[hot], tx = Math.min(Math.max(x(hot), M.l + 70), W - M.r - 70), ty = Math.max(y(p.value) - 8, 30);
        return (
          <g pointerEvents="none" data-testid="tooltip">
            <rect x={tx - 68} y={ty - 28} width="136" height="34" rx="4" fill="var(--panel)" stroke="var(--border)" />
            <text x={tx} y={ty - 14} textAnchor="middle" fontSize="11" fill="var(--text-2)">{p.label}{p.partial ? " (partial)" : ""}</text>
            <text x={tx} y={ty} textAnchor="middle" fontSize="12" fontWeight="600" fill="var(--text)">{format(p.value)} {unit}</text>
          </g>
        );
      })()}
    </svg>
  );
}
