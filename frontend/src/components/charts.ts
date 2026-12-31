/** "Nice" axis ticks from 0 to just above max. */
export function niceTicks(max: number, count = 4): number[] {
  if (!Number.isFinite(max) || max <= 0) return [0, 1];
  const raw = max / count, mag = 10 ** Math.floor(Math.log10(raw)), norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
  const top = Math.ceil(max / step - 1e-9) * step;
  const out: number[] = [];
  for (let v = 0; v <= top + step / 1e6; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

const dayMs = 86_400_000;
const t = (d: string) => Date.parse(`${d}T00:00:00Z`);

/** Trailing 7-calendar-day mean ending at each day; null unless ALL 7 days have data (no guessing across gaps). */
export function rolling7(points: { bucket: string; value: number }[]): (number | null)[] {
  const byDay = new Map(points.map((p) => [t(p.bucket), p.value]));
  return points.map((p) => {
    const end = t(p.bucket);
    let sum = 0;
    for (let k = 0; k < 7; k++) {
      const v = byDay.get(end - k * dayMs);
      if (v === undefined) return null;
      sum += v;
    }
    return sum / 7;
  });
}
