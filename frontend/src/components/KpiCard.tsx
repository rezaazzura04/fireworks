import { Info } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

export function KpiCard({ label, hint, Icon, value, sub, tone }: { label: string; hint: string; Icon: LucideIcon; value: string; sub: ReactNode; tone?: "error" }) {
  const id = useId();
  const [focused, setFocused] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const visible = !dismissed && (focused || hovered);
  return (
    <section className="panel kpi" aria-label={label}>
      <div className="kpi-icon"><Icon size={20} aria-hidden="true" /></div>
      <div>
        <div className="kpi-label">{label}
          <span className="kpi-help" onMouseEnter={() => { setHovered(true); setDismissed(false); }} onMouseLeave={() => setHovered(false)}>
            <button type="button" className="kpi-help-button" aria-label={`About ${label}`} aria-describedby={visible ? id : undefined}
              onFocus={() => { setFocused(true); setDismissed(false); }} onBlur={() => setFocused(false)}
              onKeyDown={(e) => { if (e.key === "Escape") setDismissed(true); }}>
              <Info size={16} aria-hidden="true" />
            </button>
            {visible && <span role="tooltip" id={id} className="kpi-tooltip">{hint}</span>}
          </span>
        </div>
        <div className={tone === "error" ? "kpi-value num tone-error" : "kpi-value num"}>{value}</div>
        <div className="kpi-sub">{sub}</div>
      </div>
    </section>
  );
}
