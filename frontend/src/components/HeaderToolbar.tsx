import { Menu, RefreshCw } from "lucide-react";
import { formatClock } from "../format";
import { useNow } from "../useNow";
import type { HealthState } from "../api/health";
import { BRAND } from "../brand";
import { BrandMark } from "./BrandMark";
import { DataFreshnessIndicator } from "./DataFreshnessIndicator";
import { ThemeSelector } from "./ThemeSelector";

export function HeaderToolbar({ title, health, onRefresh, onMenu }: { title: string; health: HealthState; onRefresh: () => void; onMenu: () => void }) {
  const now = useNow(1000);
  const busy = health.status === "loading" || (health.status === "ready" && !!health.refreshing);
  return (
    <header className="header">
      <button type="button" className="btn btn-icon menu-btn" aria-label="Open navigation" onClick={onMenu}>
        <Menu size={18} aria-hidden="true" />
      </button>
      <span className="brand-compact" aria-hidden="true"><BrandMark size={20} /><span>{BRAND.name}</span></span>
      <h1 className="page-title">{title}</h1>
      <span className="clock num" title="Local dashboard clock (WIB). It ticks every second and does NOT mean that new satellite data arrived.">WIB {formatClock(now)}</span>
      <DataFreshnessIndicator state={health} />
      <div className="header-actions">
        <button type="button" className="btn" title="Reload from the local database; does not contact NASA" onClick={onRefresh} disabled={busy}>
          <RefreshCw size={15} aria-hidden="true" className={busy ? "spin" : ""} /> Refresh
        </button>
        <ThemeSelector />
      </div>
    </header>
  );
}
