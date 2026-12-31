import { BarChart3, Database, Info, LayoutDashboard, Map, MapPinned, Settings } from "lucide-react";
import { BRAND } from "../brand";
import { BrandMark } from "./BrandMark";

export const NAV = [
  { id: "dashboard", label: "Dashboard", Icon: LayoutDashboard },
  { id: "map", label: "Fire Map", Icon: Map },
  { id: "analytics", label: "Analytics", Icon: BarChart3 },
  { id: "regional", label: "Regional Intelligence", Icon: MapPinned },
  { id: "data", label: "Data & Export", Icon: Database },
  { id: "settings", label: "Settings", Icon: Settings },
  { id: "about", label: "About & Methodology", Icon: Info },
] as const;
export type PageId = (typeof NAV)[number]["id"];

export function Logo() {
  return (
    <div className="logo">
      <BrandMark size={34} />
      <div>
        <div className="logo-name">{BRAND.name}</div>
        <div className="logo-sub">{BRAND.descriptor}</div>
      </div>
    </div>
  );
}

export function SidebarNavigation({ page, onNavigate }: { page: PageId; onNavigate: (p: PageId) => void }) {
  return (
    <nav aria-label="Main">
      <ul className="nav">
        {NAV.map(({ id, label, Icon }) => (
          <li key={id}>
            <button type="button" className={page === id ? "nav-item nav-active" : "nav-item"} aria-current={page === id ? "page" : undefined} onClick={() => onNavigate(id)}>
              <Icon size={18} aria-hidden="true" /> {label}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}

export function SidebarFooter() {
  return (
    <div className="side-foot">
      <strong>Source: NASA FIRMS</strong>
      <span>VIIRS 375 m active fire</span>
      <span>NOAA-20 · NOAA-21 · Suomi NPP</span>
      <span className="side-tag">{BRAND.tagline}</span>
    </div>
  );
}
