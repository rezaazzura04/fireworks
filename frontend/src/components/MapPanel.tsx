import { Layers, Flame, Landmark } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useApi } from "../api/useApi";
import type { PointCollection } from "../api/types";
import { useFilters } from "../filters/FilterContext";
import { formatStamp } from "../format";
import { useTheme } from "../theme/ThemeProvider";
import { FireMap } from "./FireMap";
import { MapLegend } from "./MapLegend";

export function MapPanel({ latestObservationUtc, tall }: { latestObservationUtc: string | null; tall?: boolean }) {
  const { query, reload } = useFilters();
  const { resolved } = useTheme();
  const state = useApi<PointCollection>("/api/points", query);
  const last = useRef<PointCollection | null>(null);
  if (state.status === "ready") last.current = state.data; // keep previous points visible while refetching
  const [showPoints, setPoints] = useState(true);
  const [showDensity, setDensity] = useState(false);
  const [noBasemap, setNoBasemap] = useState(false);
  const [showBoundaries, setBoundaries] = useState(false);
  const [bounds, setBounds] = useState<{ status: "idle" | "loading" | "ready" | "error"; data: unknown | null }>({ status: "idle", data: null });
  useEffect(() => {  // province outlines are fetched once, only when the layer is first switched on
    if (!showBoundaries || bounds.status !== "idle") return;
    setBounds({ status: "loading", data: null });
    fetch("/api/boundaries/provinces").then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then((data) => setBounds({ status: "ready", data })).catch(() => setBounds({ status: "error", data: null }));
  }, [showBoundaries, bounds.status]);
  const meta = last.current?.meta;
  const empty = state.status === "ready" && state.data.features.length === 0;

  return (
    <section className={tall ? "panel map-panel tall" : "panel map-panel"} aria-label="Fire map">
      <div className="map-toolbar" role="group" aria-label="Map layers">
        <button type="button" className={showPoints ? "chip chip-on" : "chip"} aria-pressed={showPoints} onClick={() => setPoints((v) => !v)}><Flame size={14} aria-hidden="true" /> Hotspots</button>
        <button type="button" className={showDensity ? "chip chip-on" : "chip"} aria-pressed={showDensity} onClick={() => setDensity((v) => !v)}><Layers size={14} aria-hidden="true" /> Density</button>
        <button type="button" className={showBoundaries ? "chip chip-on" : "chip"} aria-pressed={showBoundaries} onClick={() => setBoundaries((v) => !v)}><Landmark size={14} aria-hidden="true" /> Provinces</button>
        <span className="map-status" role="status">
          {state.status === "loading" && "Loading detections…"}
          {state.status === "ready" && meta && `${meta.returned.toLocaleString("en-US")} of ${meta.total.toLocaleString("en-US")} detections shown`}
        </span>
      </div>
      <div className="map-body">
        <FireMap data={last.current} theme={resolved} showPoints={showPoints} showDensity={showDensity} boundaries={bounds.data} showBoundaries={showBoundaries && bounds.status === "ready"} onBasemapFallback={() => setNoBasemap(true)} />
        {empty && (
          <div className="map-overlay" role="status">
            <strong>No detections in this window</strong>
            <span>{latestObservationUtc ? `Newest stored observation: ${formatStamp(latestObservationUtc, "UTC")}.` : "No observations stored yet. Run an ingest (see README)."}</span>
          </div>
        )}
        {state.status === "error" && (
          <div className="map-overlay state-error" role="alert">
            <strong>Could not load detections</strong><span>{state.message}</span>
            <button type="button" className="btn" onClick={reload}>Retry</button>
          </div>
        )}
        <MapLegend />
      </div>
      {meta?.truncated && <p className="map-note">Showing the {meta.returned.toLocaleString("en-US")} highest-FRP detections of {meta.total.toLocaleString("en-US")} matching. KPIs count all of them.</p>}
      {showBoundaries && bounds.status === "error" && <p className="map-note" role="status">Province outlines are unavailable: no boundary file is loaded (see README, "Province boundaries").</p>}
      {showBoundaries && bounds.status === "ready" && <p className="map-note">Province outlines are simplified (about a few km accuracy) and are not an official boundary reference.</p>}
      {noBasemap && <p className="map-note">Basemap could not be loaded (offline or blocked); hotspots are drawn without coastlines.</p>}
      <p className="map-note">Points are satellite detections at VIIRS 375 m resolution, not fire perimeters.</p>
    </section>
  );
}
