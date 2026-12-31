import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const h = vi.hoisted(() => ({ maps: [] as any[] })); // eslint-disable-line @typescript-eslint/no-explicit-any

vi.mock("maplibre-gl", () => {
  class FakeMap {
    handlers: Record<string, ((e?: unknown) => void)[]> = {};
    sources: Record<string, { setData: ReturnType<typeof vi.fn>; spec: unknown }> = {};
    layers: Record<string, unknown> = {};
    styleLoaded = true;
    setStyle = vi.fn(); setLayoutProperty = vi.fn(); fitBounds = vi.fn(); addControl = vi.fn(); remove = vi.fn();
    constructor(public opts: unknown) { h.maps.push(this); }
    on(type: string, a: unknown, b?: unknown) { (this.handlers[type] ??= []).push((typeof a === "function" ? a : b) as () => void); }
    fire(type: string, e?: unknown) { (this.handlers[type] ?? []).forEach((fn) => fn(e)); }
    wipeStyle() { this.sources = {}; this.layers = {}; } // what setStyle does to custom layers
    getSource(id: string) { return this.sources[id]; }
    addSource(id: string, spec: unknown) { this.sources[id] = { setData: vi.fn(), spec }; }
    getLayer(id: string) { return this.layers[id]; }
    addLayer(spec: { id: string }) { this.layers[spec.id] = spec; }
    isStyleLoaded() { return this.styleLoaded; }
    getCanvas() { return { style: {} }; }
  }
  class Stub { constructor(..._a: unknown[]) {} }
  return {
    Map: FakeMap,
    NavigationControl: Stub,
    ScaleControl: Stub,
    Popup: Stub,
  };
});

import { FireMap } from "../components/FireMap";
import { KpiRow } from "../components/KpiRow";
import { Headline } from "../components/Headline";
import { MapPanel } from "../components/MapPanel";
import { FilterBar } from "../components/FilterBar";
import { FilterProvider } from "../filters/FilterContext";
import { STYLE_URL, INDONESIA_BOUNDS } from "../map/styles";
import { ThemeProvider } from "../theme/ThemeProvider";
import type { PointCollection } from "../api/types";

const fc = (n: number, truncated = false): PointCollection => ({
  type: "FeatureCollection", meta: { total: truncated ? n + 5 : n, returned: n, truncated, limit: 20000 },
  features: Array.from({ length: n }, (_, i) => ({ type: "Feature" as const, geometry: { type: "Point" as const, coordinates: [113 + i, -2] as [number, number] },
    properties: { time_utc: "2026-08-28T01:00:00Z", frp: 10 + i, confidence: "h", satellite: "N20", instrument: "VIIRS", source: "VIIRS_NOAA20_NRT" } })),
});
const map = () => h.maps[h.maps.length - 1];
beforeEach(() => { h.maps.length = 0; localStorage.clear(); });

describe("FireMap", () => {
  it("fits all Indonesia with control clearance on initial view and reset", async () => {
    render(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} />);
    expect(map().opts.bounds).toEqual(INDONESIA_BOUNDS);
    expect(INDONESIA_BOUNDS[0][0]).toBeLessThanOrEqual(94.5);
    expect(INDONESIA_BOUNDS[1][0]).toBeGreaterThanOrEqual(141.5);
    expect(INDONESIA_BOUNDS[0][1]).toBeLessThanOrEqual(-11.5);
    expect(INDONESIA_BOUNDS[1][1]).toBeGreaterThanOrEqual(6.5);
    expect(map().opts.fitBoundsOptions.padding).toBeGreaterThanOrEqual(48);
    expect(map().addControl.mock.calls[0][1]).toBe("top-right");
    await userEvent.click(screen.getByRole("button", { name: "Fit map to Indonesia" }));
    expect(map().fitBounds).toHaveBeenCalledWith(INDONESIA_BOUNDS, { padding: map().opts.fitBoundsOptions.padding });
  });
  it("outlines light-theme points with a one-pixel dark stroke", () => {
    render(<FireMap data={fc(1)} theme="light" showPoints showDensity={false} />);
    act(() => map().fire("style.load"));
    expect(map().layers["fires-points"].paint["circle-stroke-color"]).toBe("#7a2e00");
    expect(map().layers["fires-points"].paint["circle-stroke-width"]).toBe(1);
  });
  it("starts with the dark basemap and installs hotspot layers on style.load", () => {
    render(<FireMap data={fc(2)} theme="dark" showPoints showDensity={false} />);
    expect(map().opts.style).toBe(STYLE_URL.dark);
    act(() => map().fire("style.load"));
    expect(Object.keys(map().layers)).toEqual(["provinces-line", "fires-heat", "fires-points"]); // outlines are added first so hotspots draw on top
    expect(map().sources.fires.spec.data.features).toHaveLength(2);
    expect(map().layers["fires-heat"].layout.visibility).toBe("none");
    expect(map().layers["fires-points"].layout.visibility).toBe("visible");
  });

  it("theme switch calls setStyle with the light basemap and re-installs layers with the SAME data", () => {
    const { rerender } = render(<FireMap data={fc(3)} theme="dark" showPoints showDensity={false} />);
    act(() => map().fire("style.load"));
    rerender(<FireMap data={fc(3)} theme="light" showPoints showDensity={false} />);
    expect(map().setStyle).toHaveBeenCalledWith(STYLE_URL.light);
    map().wipeStyle(); // basemap swap removes custom layers
    act(() => map().fire("style.load"));
    expect(Object.keys(map().layers)).toEqual(["provinces-line", "fires-heat", "fires-points"]);
    expect(map().sources.fires.spec.data.features).toHaveLength(3);
    expect(h.maps).toHaveLength(1); // same map instance: viewport is preserved
  });

  it("pushes new data and toggles layer visibility without recreating the map", () => {
    const { rerender } = render(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} />);
    act(() => map().fire("style.load"));
    rerender(<FireMap data={fc(4)} theme="dark" showPoints={false} showDensity />);
    expect(map().sources.fires.setData).toHaveBeenLastCalledWith(expect.objectContaining({ features: expect.any(Array) }));
    expect(map().sources.fires.setData.mock.lastCall[0].features).toHaveLength(4);
    expect(map().setLayoutProperty).toHaveBeenCalledWith("fires-heat", "visibility", "visible");
    expect(map().setLayoutProperty).toHaveBeenCalledWith("fires-points", "visibility", "none");
  });

  it("falls back to a blank basemap (hotspots still drawn) only when the style itself fails", () => {
    const onFallback = vi.fn();
    render(<FireMap data={fc(1)} theme="light" showPoints showDensity={false} onBasemapFallback={onFallback} />);
    map().fire("error", { sourceId: "carto", tile: {} }); // tile error: ignored
    expect(onFallback).not.toHaveBeenCalled();
    map().styleLoaded = false;
    map().fire("error", { error: new Error("style fetch failed") });
    expect(onFallback).toHaveBeenCalledTimes(1);
    expect(map().setStyle).toHaveBeenCalledWith(expect.objectContaining({ version: 8, sources: {} }));
  });
});

function mockFetch(routes: Record<string, unknown | number>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    const key = Object.keys(routes).find((k) => url.startsWith(k))!;
    const v = routes[key];
    return typeof v === "number" ? ({ ok: false, status: v, json: async () => ({}) } as Response) : ({ ok: true, status: 200, json: async () => v } as Response);
  }));
  return calls;
}
const summary = { detections: 6883, detections_in_indonesia: null, high_confidence: 2417, frp_sum_mw: 1248.64, frp_missing_count: 3, provinces_attributed: null, provinces_unavailable_reason: "administrative boundaries not loaded (province attribution missing)" };
const wrap = (ui: React.ReactNode) => render(<ThemeProvider><FilterProvider>{ui}</FilterProvider></ThemeProvider>);

describe("dashboard data wiring", () => {
  it("KPIs show real values, exclude-missing-FRP note, and provinces as unavailable (not invented)", async () => {
    mockFetch({ "/api/summary": summary });
    wrap(<><Headline observationAgeMinutes={10} /><KpiRow /></>);
    await waitFor(() => expect(screen.getByLabelText("Detection overview")).toHaveTextContent("6,883 detections"));
    expect(await screen.findByText("2,417")).toBeInTheDocument();
    expect(await screen.findByText("1,248.6")).toBeInTheDocument();
    expect(screen.getByText("3 detections without FRP excluded")).toBeInTheDocument();
    expect(screen.getByText(/administrative boundaries not loaded \(province attribution missing\)/)).toBeInTheDocument();
  });

  it("KPI error state says Unavailable instead of showing zeros", async () => {
    mockFetch({ "/api/summary": 500 });
    wrap(<KpiRow />);
    await waitFor(() => expect(screen.getAllByText("Unavailable").length).toBe(3)); // all three cards, province card included
  });

  it("KPIs, map points and facets use the SAME filter query; changing a filter updates both", async () => {
    const calls = mockFetch({ "/api/summary": summary, "/api/points": fc(1), "/api/facets": { satellites: ["N20", "N21"] } });
    wrap(<><FilterBar /><KpiRow /><MapPanel latestObservationUtc={null} /></>);
    await screen.findByText("2,417");
    const q = (path: string) => calls.filter((c) => c.startsWith(path) && !new URLSearchParams(c.split("?")[1]).has("probe")).map((c) => c.split("?")[1]);
    await waitFor(() => expect(q("/api/summary").at(-1)).toBe(q("/api/points").at(-1)));
    await userEvent.selectOptions(screen.getByLabelText("Confidence"), "h");
    await waitFor(() => expect(q("/api/summary").at(-1)).toContain("confidence=h"));
    await waitFor(() => expect(q("/api/points").at(-1)).toContain("confidence=h"));
    expect(q("/api/summary").at(-1)).toBe(q("/api/points").at(-1));
  });

  it("map panel: empty window overlay mentions newest stored observation; truncation is disclosed", async () => {
    mockFetch({ "/api/points": fc(0) });
    const { unmount } = wrap(<MapPanel latestObservationUtc="2026-08-20T10:00:00Z" />);
    expect(await screen.findByText("No detections in this window")).toBeInTheDocument();
    expect(screen.getByText(/20 Aug 2026 10:00 UTC/)).toBeInTheDocument();
    unmount();
    mockFetch({ "/api/points": fc(2, true) });
    wrap(<MapPanel latestObservationUtc={null} />);
    expect(await screen.findByText(/highest-FRP detections of 7 matching/)).toBeInTheDocument();
  });

  it("map panel: API failure shows an alert with retry", async () => {
    mockFetch({ "/api/points": 503 });
    wrap(<MapPanel latestObservationUtc={null} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load detections");
  });
});

describe("province KPI, filter and boundary layer", () => {
  it("KPI shows the attributed-province count with honest coverage text", async () => {
    mockFetch({ "/api/summary": { ...summary, provinces_attributed: 17, provinces_unavailable_reason: null, province_coverage: { attributed: 900, unmatched: 100, pending: 0 } } });
    wrap(<KpiRow />);
    expect(await screen.findByText("17")).toBeInTheDocument();
    expect(screen.getByText("90.0% of detections attributed · 100 outside polygons")).toBeInTheDocument();
  });
  it("KPI reports pending rows, and an empty window gives a dash plus the reason (never 0)", async () => {
    mockFetch({ "/api/summary": { ...summary, provinces_attributed: 3, provinces_unavailable_reason: null, province_coverage: { attributed: 50, unmatched: 0, pending: 50 } } });
    const { unmount } = wrap(<KpiRow />);
    expect(await screen.findByText("50.0% of detections attributed · 50 pending")).toBeInTheDocument();
    unmount();
    mockFetch({ "/api/summary": { ...summary, detections: 0, provinces_attributed: null, provinces_unavailable_reason: "no detections for these filters" } });
    wrap(<KpiRow />);
    expect(await screen.findByText("no detections for these filters")).toBeInTheDocument();
  });
  it("province dropdown appears only when provinces exist and joins the shared query", async () => {
    const calls = mockFetch({ "/api/summary": summary, "/api/points": fc(1), "/api/facets": { satellites: ["N20"], provinces: ["Kalimantan Tengah", "Riau"] } });
    wrap(<><FilterBar /><KpiRow /><MapPanel latestObservationUtc={null} /></>);
    const sel = await screen.findByLabelText("Province");
    await userEvent.selectOptions(sel, "Riau");
    const q = (p: string) => calls.filter((c) => c.startsWith(p)).map((c) => c.split("?")[1]).at(-1);
    await waitFor(() => expect(q("/api/summary")).toContain("province=Riau"));
    await waitFor(() => expect(q("/api/points")).toContain("province=Riau"));
    expect(q("/api/summary")).toBe(q("/api/points"));
  });
  it("no province dropdown when no province data exists", async () => {
    mockFetch({ "/api/summary": summary, "/api/points": fc(0), "/api/facets": { satellites: ["N20"], provinces: [] } });
    wrap(<FilterBar />);
    await screen.findByLabelText("Satellite (FIRMS code)");
    expect(screen.queryByLabelText("Province")).toBeNull();
  });
  it("FireMap adds the outline layer under the hotspots, themed, and toggles it", () => {
    const geo = { type: "FeatureCollection", features: [{ type: "Feature", properties: { PROVINSI: "X" }, geometry: { type: "Polygon", coordinates: [] } }] };
    const { rerender } = render(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} boundaries={geo} showBoundaries />);
    act(() => map().fire("style.load"));
    expect(map().sources.provinces.spec.data).toBe(geo);
    expect(map().layers["provinces-line"].layout.visibility).toBe("visible");
    const darkColor = map().layers["provinces-line"].paint["line-color"];
    rerender(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} boundaries={geo} showBoundaries={false} />);
    expect(map().setLayoutProperty).toHaveBeenCalledWith("provinces-line", "visibility", "none");
    h.maps.length = 0;
    render(<FireMap data={fc(1)} theme="light" showPoints showDensity={false} boundaries={geo} showBoundaries />);
    act(() => map().fire("style.load"));
    expect(map().layers["provinces-line"].paint["line-color"]).not.toBe(darkColor);   // legible on the light basemap
  });
  it("outline data arriving later is pushed into the source (not only at style load)", () => {
    const geo = { type: "FeatureCollection", features: [] };
    const { rerender } = render(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} />);
    act(() => map().fire("style.load"));
    rerender(<FireMap data={fc(1)} theme="dark" showPoints showDensity={false} boundaries={geo} showBoundaries />);
    expect(map().sources.provinces.setData).toHaveBeenLastCalledWith(geo);
  });
  it("MapPanel fetches the outlines lazily, once, and explains a 404", async () => {
    const calls = mockFetch({ "/api/points": fc(1), "/api/boundaries/provinces": { type: "FeatureCollection", features: [] } });
    wrap(<MapPanel latestObservationUtc={null} />);
    await screen.findByText("1 of 1 detections shown");
    expect(calls.some((c) => c.startsWith("/api/boundaries"))).toBe(false);          // not fetched until asked
    await userEvent.click(screen.getByRole("button", { name: /Provinces/ }));
    expect(await screen.findByText(/Province outlines are simplified/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Provinces/ }));
    await userEvent.click(screen.getByRole("button", { name: /Provinces/ }));
    expect(calls.filter((c) => c.startsWith("/api/boundaries"))).toHaveLength(1);    // cached
  });
  it("MapPanel: unavailable outlines show a note and the map keeps working", async () => {
    mockFetch({ "/api/points": fc(1), "/api/boundaries/provinces": 404 });
    wrap(<MapPanel latestObservationUtc={null} />);
    await screen.findByText("1 of 1 detections shown");
    await userEvent.click(screen.getByRole("button", { name: /Provinces/ }));
    expect(await screen.findByText(/Province outlines are unavailable: no boundary file is loaded/)).toBeInTheDocument();
    expect(screen.getByText("1 of 1 detections shown")).toBeInTheDocument();
  });
});
