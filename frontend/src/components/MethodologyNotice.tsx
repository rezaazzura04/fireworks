import { Info } from "lucide-react";

export function MethodologyNotice() {
  return (
    <aside className="panel notes" aria-label="Important notes">
      <h2 className="panel-title"><Info size={16} aria-hidden="true" /> Important notes</h2>
      <ul>
        <li>Satellite detections are not the same as confirmed fires.</li>
        <li>Detection counts are not the number of individual fire events.</li>
        <li>FRP (Fire Radiative Power, MW) is a proxy for fire intensity, not a danger index.</li>
        <li>Location uncertainty, clouds, and data gaps affect VIIRS 375 m detections.</li>
      </ul>
    </aside>
  );
}
