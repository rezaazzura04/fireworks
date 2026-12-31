import { FRP_BUCKETS, NO_FRP_COLOR } from "../map/buckets";

export function MapLegend() {
  return (
    <div className="legend" aria-label="FRP legend">
      <span className="legend-title">FRP (MW)</span>
      {FRP_BUCKETS.map((b) => (
        <span key={b.label} className="legend-item"><span className="swatch" style={{ background: b.color }} />{b.label}</span>
      ))}
      <span className="legend-item"><span className="swatch" style={{ background: NO_FRP_COLOR }} />n/a</span>
    </div>
  );
}
