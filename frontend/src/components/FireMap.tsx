import * as maplibregl from "maplibre-gl";
import { Maximize2 } from "lucide-react";
import { useEffect, useRef } from "react";
import type { PointCollection } from "../api/types";
import { frpColorExpression } from "../map/buckets";
import { buildPopup } from "../map/popup";
import { blankStyle, INDONESIA_BOUNDS, STYLE_URL } from "../map/styles";

const EMPTY = { type: "FeatureCollection", features: [] } as const;
const FIT_PADDING = 48;
interface Live { data: PointCollection | null; theme: "dark" | "light"; showPoints: boolean; showDensity: boolean; fallback: boolean; boundaries: unknown | null; showBoundaries: boolean }

/* eslint-disable @typescript-eslint/no-explicit-any */
function installLayers(map: maplibregl.Map, s: Live) {
  // setStyle() (theme switch) wipes custom sources/layers; this re-adds them from the latest data/toggles.
  if (!map.getSource("fires")) map.addSource("fires", { type: "geojson", data: (s.data ?? EMPTY) as any });
  if (!map.getSource("provinces")) map.addSource("provinces", { type: "geojson", data: (s.boundaries ?? EMPTY) as any });
  if (!map.getLayer("provinces-line"))
    map.addLayer({
      id: "provinces-line", type: "line", source: "provinces", layout: { visibility: s.showBoundaries ? "visible" : "none" },
      paint: { "line-color": s.theme === "dark" ? "rgba(232,238,245,0.45)" : "rgba(23,33,43,0.45)", "line-width": 0.8 } as any,
    });
  if (!map.getLayer("fires-heat"))
    map.addLayer({
      id: "fires-heat", type: "heatmap", source: "fires",
      layout: { visibility: s.showDensity ? "visible" : "none" },
      paint: {
        "heatmap-weight": ["interpolate", ["linear"], ["coalesce", ["get", "frp"], 1], 0, 0.15, 100, 1],
        "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 8, 8, 26],
        "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"], 0, "rgba(255,194,71,0)", 0.3, "rgba(255,194,71,0.5)", 0.6, "rgba(245,112,26,0.75)", 1, "rgba(232,67,26,0.92)"],
      } as any,
    });
  if (!map.getLayer("fires-points"))
    map.addLayer({
      id: "fires-points", type: "circle", source: "fires",
      layout: { visibility: s.showPoints ? "visible" : "none" },
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 2, 6, 3.5, 10, 7],
        "circle-color": frpColorExpression as any, "circle-opacity": 0.85,
        "circle-stroke-width": s.theme === "dark" ? 0.5 : 1, "circle-stroke-color": s.theme === "dark" ? "rgba(0,0,0,0.5)" : "#7a2e00",
      } as any,
    });
}

export function FireMap(props: { data: PointCollection | null; theme: "dark" | "light"; showPoints: boolean; showDensity: boolean; boundaries?: unknown | null; showBoundaries?: boolean; onBasemapFallback?: () => void }) {
  const { data, theme, showPoints, showDensity, onBasemapFallback } = props;
  const boundaries = props.boundaries ?? null, showBoundaries = props.showBoundaries ?? false;
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const live = useRef<Live>({ data, theme, showPoints, showDensity, fallback: false, boundaries, showBoundaries });
  live.current = { ...live.current, data, theme, showPoints, showDensity, boundaries, showBoundaries };
  const prevTheme = useRef(theme);
  const cb = useRef(onBasemapFallback);
  cb.current = onBasemapFallback;

  useEffect(() => {
    const map = new maplibregl.Map({
      container: el.current as HTMLElement, style: STYLE_URL[live.current.theme] as any,
      bounds: INDONESIA_BOUNDS, fitBoundsOptions: { padding: FIT_PADDING }, attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
    map.on("style.load", () => installLayers(map, live.current));
    map.on("error", (e: any) => {
      // Only a failed basemap *style* triggers the fallback; individual tile errors do not.
      if (!e?.sourceId && !e?.tile && !map.isStyleLoaded() && !live.current.fallback) {
        live.current.fallback = true;
        cb.current?.();
        map.setStyle(blankStyle(live.current.theme) as any);
      }
    });
    map.on("click", "fires-points", (e: any) => {
      const f = e.features?.[0];
      if (!f) return;
      const [lon, lat] = f.geometry.coordinates as [number, number];
      new maplibregl.Popup({ maxWidth: "280px" }).setLngLat([lon, lat]).setDOMContent(buildPopup(f.properties, lon, lat)).addTo(map);
    });
    map.on("mouseenter", "fires-points", () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", "fires-points", () => (map.getCanvas().style.cursor = ""));
    mapRef.current = map;
    return () => { map.remove(); mapRef.current = null; };
  }, []);

  useEffect(() => {
    (mapRef.current?.getSource("fires") as maplibregl.GeoJSONSource | undefined)?.setData((data ?? EMPTY) as any);
  }, [data]);

  useEffect(() => {
    (mapRef.current?.getSource("provinces") as maplibregl.GeoJSONSource | undefined)?.setData((boundaries ?? EMPTY) as any);
  }, [boundaries]);

  useEffect(() => {
    const m = mapRef.current;
    if (m?.getLayer("provinces-line")) m.setLayoutProperty("provinces-line", "visibility", showBoundaries ? "visible" : "none");
  }, [showBoundaries]);

  useEffect(() => {
    const m = mapRef.current;
    if (!m) return;
    if (m.getLayer("fires-points")) m.setLayoutProperty("fires-points", "visibility", showPoints ? "visible" : "none");
    if (m.getLayer("fires-heat")) m.setLayoutProperty("fires-heat", "visibility", showDensity ? "visible" : "none");
  }, [showPoints, showDensity]);

  useEffect(() => {
    if (prevTheme.current === theme) return;
    prevTheme.current = theme;
    // Viewport is kept by MapLibre; 'style.load' re-installs the hotspot layers with current data/filters.
    mapRef.current?.setStyle((live.current.fallback ? blankStyle(theme) : STYLE_URL[theme]) as any);
  }, [theme]);

  return (
    <div className="map-wrap">
      <div ref={el} className="map-canvas" role="region" aria-label="Hotspot map of Indonesia" />
      <button type="button" className="btn btn-icon map-fit" aria-label="Fit map to Indonesia" title="Fit to Indonesia"
        onClick={() => mapRef.current?.fitBounds(INDONESIA_BOUNDS, { padding: FIT_PADDING })}>
        <Maximize2 size={16} aria-hidden="true" />
      </button>
    </div>
  );
}
