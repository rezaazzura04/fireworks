/** FRP intensity classes (MW). Shared by the map paint expression AND the legend, same in both themes. */
export const FRP_BUCKETS = [
  { min: 0, max: 10, label: "< 10", color: "#ffc247" },
  { min: 10, max: 50, label: "10 – 50", color: "#ff9a2e" },
  { min: 50, max: 100, label: "50 – 100", color: "#f5701a" },
  { min: 100, max: Infinity, label: "≥ 100", color: "#e8431a" },
] as const;
export const NO_FRP_COLOR = "#9aa9ba";

export function frpBucket(frp: number | null | undefined) {
  if (frp == null || !Number.isFinite(frp)) return null;
  return FRP_BUCKETS.find((b) => frp >= b.min && frp < b.max) ?? FRP_BUCKETS[FRP_BUCKETS.length - 1];
}

export const frpColorExpression: unknown[] = [
  "case", ["==", ["get", "frp"], null], NO_FRP_COLOR,
  ["step", ["get", "frp"], FRP_BUCKETS[0].color, ...FRP_BUCKETS.slice(1).flatMap((b) => [b.min, b.color])],
];
