import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("maplibre-gl", () => {
  class M { on() {} addControl() {} remove() {} getSource() {} getLayer() {} setStyle() {} fitBounds() {} getCanvas() { return { style: {} }; } isStyleLoaded() { return true; } }
  class S { constructor(..._a: unknown[]) {} }
  return {
    Map: M,
    NavigationControl: S,
    ScaleControl: S,
    Popup: S,
  };
});
import { AppShell } from "../components/AppShell";
import { FilterProvider } from "../filters/FilterContext";
import { AnalyticsPage } from "../pages/AnalyticsPage";
import { cellLabel, RegionalPage } from "../pages/RegionalPage";
import { ThemeProvider } from "../theme/ThemeProvider";

const pt = (bucket: string, detections: number, frp: number, partial = false) => ({ bucket, detections, high_confidence: 1, frp_sum_mw: frp, frp_missing_count: 0, partial });
const days = Array.from({ length: 8 }, (_, i) => pt(`2026-08-${String(20 + i).padStart(2, "0")}`, 100 + i * 10, 500 + i, i === 7));
const bd = {
  by_confidence: [{ confidence: "n", detections: 700, frp_sum_mw: 1 }, { confidence: "h", detections: 200, frp_sum_mw: 1 }, { confidence: "unknown", detections: 100, frp_sum_mw: 0 }],
  by_satellite: [{ satellite: "N20", detections: 600, high_confidence: 100, frp_sum_mw: 4000.55, frp_mean_mw: 6.7, frp_max_mw: 99 }, { satellite: "N21", detections: 400, high_confidence: 100, frp_sum_mw: 0, frp_mean_mw: null, frp_max_mw: null }],
  stats: { detections: 1000, detections_with_frp: 600, days_with_data: 8, first_acquisition_utc: "2026-08-20T00:00:00Z", last_acquisition_utc: "2026-08-27T10:00:00Z", peak_day: { day: "2026-08-27", detections: 170 }, frp_mean_mw: 6.7, frp_max_mw: 99, frp_median_mw: 4.2, frp_p95_mw: 20 },
};
const grid = { cell_degrees: 0.5, rank_by: "detections", total_cells: 40, cells: [
  { rank: 1, lat_min: -2.5, lat_max: -2, lon_min: 113, lon_max: 113.5, center_lat: -2.25, center_lon: 113.25, detections: 300, high_confidence: 10, frp_sum_mw: 900.5 },
  { rank: 2, lat_min: 0.5, lat_max: 1, lon_min: 101.5, lon_max: 102, center_lat: 0.75, center_lon: 101.75, detections: 120, high_confidence: 5, frp_sum_mw: 400 }] };

const provs = { rank_by: "detections", boundary_status: "ok", boundary_version: "indonesia-38-provinces-97f23f73", note: "x",
  coverage: { provinces: 2, attributed: 900, unmatched: 100, pending: 0, total: 1000 },
  provinces: [{ rank: 1, province: "Kalimantan Tengah", detections: 600, high_confidence: 50, frp_sum_mw: 3000.4, share_of_detections: 0.6 },
              { rank: 2, province: "Riau", detections: 300, high_confidence: 20, frp_sum_mw: 1200, share_of_detections: 0.3 }] };

let calls: string[];
function mock(over: Record<string, unknown | number> = {}) {
  calls = [];
  const routes: Record<string, unknown | number> = {
    "/api/analytics/timeseries": { points: days, missing_buckets: [], bucket: "day", tz: "wib" }, "/api/analytics/breakdown": bd, "/api/regions/grid": grid, "/api/regions/provinces": provs,
    "/api/facets": { satellites: ["N20"] }, "/api/health": null, "/api/points": { type: "FeatureCollection", features: [], meta: { total: 0, returned: 0, truncated: false, limit: 1 } },
    "/api/summary": { detections: 0, high_confidence: 0, frp_sum_mw: 0, frp_missing_count: 0 }, "/api/observations": { total: 0, items: [], meta: { export_max_rows: 1000 } }, ...over,
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    const k = Object.keys(routes).find((r) => url.startsWith(r))!;
    const v = routes[k];
    return typeof v === "number" ? ({ ok: false, status: v, json: async () => ({}) } as Response) : ({ ok: true, status: 200, json: async () => v } as Response);
  }));
}
const wrap = (ui: React.ReactNode) => render(<ThemeProvider><FilterProvider>{ui}</FilterProvider></ThemeProvider>);
const last = (p: string) => new URLSearchParams([...calls].reverse().find((c) => c.startsWith(p))!.split("?")[1]);
beforeEach(() => vi.unstubAllGlobals());

describe("Analytics page", () => {
  it("shows chart, stats, distribution and satellite table from the API values", async () => {
    mock(); wrap(<AnalyticsPage />);
    expect(await screen.findByRole("group", { name: /Daily detections: 8 values from 2026-08-20 to 2026-08-27; peak 170/ })).toBeInTheDocument();
    const dist = await screen.findByLabelText("Confidence distribution");
    expect(within(dist).getByText("Nominal")).toBeInTheDocument();
    expect(within(dist).getByText("Unknown (not reported)")).toBeInTheDocument();
    expect(screen.getByText("700 · 70.0%")).toBeInTheDocument();
    expect(screen.getByText("2026-08-27 · 170")).toBeInTheDocument();
    expect(screen.getByText("6.7 / 4.2")).toBeInTheDocument();               // mean / median
    const n21 = screen.getByRole("row", { name: /N21/ });
    expect(within(n21).getAllByText("—")).toHaveLength(2);                    // no FRP -> dash, not 0
    expect(screen.getByText(/Line: 7-day average/)).toBeInTheDocument();
    expect(screen.getByText(/partial periods/)).toBeInTheDocument();
  });
  it("sends the shared filters and the bucket; toggles change bucket and unit", async () => {
    mock(); wrap(<AnalyticsPage />);
    await screen.findByRole("group", { name: /Daily detections/ });
    expect(last("/api/analytics/timeseries").get("bucket")).toBe("day");
    expect(last("/api/analytics/timeseries").get("start")).toBe(last("/api/analytics/breakdown").get("start"));
    await userEvent.click(screen.getByRole("radio", { name: "Weekly" }));
    await waitFor(() => expect(last("/api/analytics/timeseries").get("bucket")).toBe("week"));
    await userEvent.click(screen.getByRole("radio", { name: "FRP (MW)" }));
    expect(await screen.findByRole("group", { name: /^Weekly summed FRP:/ })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Confidence"), "h");
    await waitFor(() => expect(last("/api/analytics/timeseries").get("confidence")).toBe("h"));
    expect(last("/api/analytics/breakdown").get("confidence")).toBe("h");
  });
  it("is honest about short history and data gaps", async () => {
    mock({ "/api/analytics/timeseries": { points: [pt("2026-08-27", 10, 5), pt("2026-08-29", 20, 7)], missing_buckets: ["2026-08-28"], bucket: "day", tz: "wib" } });
    wrap(<AnalyticsPage />);
    expect(await screen.findByText(/Only 2 daily value\(s\)/)).toBeInTheDocument();
    expect(screen.getByText(/2026-08-28\. These are gaps in data, not zero detections/)).toBeInTheDocument();
    expect(screen.queryByText(/Line: 7-day average/)).toBeNull();
  });
  it("empty and error states; seasonal panel never shows fake data", async () => {
    mock({ "/api/analytics/timeseries": { points: [], missing_buckets: [] }, "/api/analytics/breakdown": { ...bd, by_confidence: [], by_satellite: [], stats: { ...bd.stats, detections: 0 } } });
    const { unmount } = wrap(<AnalyticsPage />);
    expect((await screen.findAllByText("No detections for these filters")).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Needs about a year of history")).toBeInTheDocument();
    unmount();
    mock({ "/api/analytics/timeseries": 500 }); wrap(<AnalyticsPage />);
    expect(await screen.findByText("Could not load the trend")).toBeInTheDocument();
  });
});

describe("Regional page", () => {
  it("ranks grid cells, labels them as cells (not provinces), and passes cell size / rank_by", async () => {
    mock(); wrap(<RegionalPage />);
    await userEvent.click(screen.getByRole("radio", { name: "Grid cells" }));
    expect(await screen.findByText(/Grid-cell ranking, not provinces/)).toBeInTheDocument();
    expect(await screen.findAllByText("2.50°S–2.00°S, 113.00°E–113.50°E")).not.toHaveLength(0);
    expect(screen.getByText(/Showing 2 of 40 occupied 0.5° cells/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Cell size"), "1");
    await userEvent.selectOptions(screen.getByLabelText("Rank by"), "frp");
    await waitFor(() => expect(last("/api/regions/grid").get("rank_by")).toBe("frp"));
    expect(last("/api/regions/grid").get("cell")).toBe("1");
    expect(last("/api/regions/grid").get("start")).toBeTruthy();
  });
  it("cellLabel formats hemispheres", () => {
    expect(cellLabel({ lat_min: -2.5, lat_max: -2, lon_min: 113, lon_max: 113.5 })).toBe("2.50°S–2.00°S, 113.00°E–113.50°E");
    expect(cellLabel({ lat_min: 0.5, lat_max: 1, lon_min: 101.5, lon_max: 102 })).toBe("0.50°N–1.00°N, 101.50°E–102.00°E");
  });
  it("empty / error", async () => {
    mock({ "/api/regions/grid": { ...grid, cells: [] } });
    const { unmount } = wrap(<RegionalPage />);
    await userEvent.click(screen.getByRole("radio", { name: "Grid cells" }));
    expect(await screen.findByText("No detections for these filters")).toBeInTheDocument();
    unmount(); mock({ "/api/regions/grid": 500 }); wrap(<RegionalPage />);
    await userEvent.click(screen.getByRole("radio", { name: "Grid cells" }));
    expect(await screen.findByText("Could not load cells")).toBeInTheDocument();
  });
});

describe("every sidebar page now has real content", () => {
  const health = {
    api: { status: "ok" }, database: { status: "ok", observation_count: 5 },
    firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: "2026-08-28T00:15:00Z", ingest_running: false },
    observations: { latest_acquisition_utc: "2026-08-28T00:00:00Z", age_minutes: 10, freshness: "recent", stale_after_minutes: 360 },
    data_status: { state: "fresh", ingest_failed: false, never_succeeded: false, observation_stale: false, ingest_overdue: false, last_success_age_minutes: 3 },
    scheduler: { enabled: false, running: false, interval_minutes: 15, ticks: 0, last_tick_at: null, last_result: null, last_error: null, note: "disabled (SCHEDULER_ENABLED=false)" },
  };
  it("no page shows the 'not implemented' placeholder; each shows its own landmark", async () => {
    mock({ "/api/health": health });
    wrap(<AppShell />);
    const expectations: [RegExp, RegExp | string][] = [
      [/Fire Map/, "Fire map"], [/Analytics/, "Activity trend"], [/Regional Intelligence/, "Province ranking"],
      [/Data & Export/, "Observations table"], [/Settings/, "Appearance"], [/About & Methodology/, "What this is"],
    ];
    for (const [nav, marker] of expectations) {
      await userEvent.click(screen.getByRole("button", { name: nav }));
      await waitFor(() => expect(typeof marker === "string" ? (screen.queryByLabelText(marker) ?? screen.queryByText(marker)) : screen.queryByText(marker)).not.toBeNull());
      expect(screen.queryByText(/is not implemented yet/)).toBeNull();
    }
  });
  it("settings shows read-only server config and the theme control; about states key limitations", async () => {
    mock({ "/api/health": health });
    wrap(<AppShell />);
    await userEvent.click(screen.getByRole("button", { name: /Settings/ }));
    expect(await screen.findByText("Yes (server-side, never shown)")).toBeInTheDocument();
    expect(screen.getByText("360 min")).toBeInTheDocument();
    expect(screen.getAllByRole("radiogroup", { name: "Color theme" })).toHaveLength(2); // header shortcut + settings page
    await userEvent.click(screen.getByRole("button", { name: /About & Methodology/ }));
    expect(screen.getByText(/Not a confirmed fire/)).toBeInTheDocument();
    expect(screen.getByText(/absence of a detection is not absence of fire/)).toBeInTheDocument();
    expect(screen.getByText(/never as zero/)).toBeInTheDocument();
  });
});

describe("province ranking view", () => {
  it("shows ranking, honest coverage numbers and the boundary version", async () => {
    mock(); wrap(<RegionalPage />);
    await userEvent.click(screen.getByRole("button", { name: "All areas" }));
    const panel = await screen.findByLabelText("Province ranking");
    expect(await within(panel).findAllByText("Kalimantan Tengah")).not.toHaveLength(0);
    expect(within(panel).getByText("600 · 60.0%")).toBeInTheDocument();
    expect(within(panel).getByText(/900 of 1,000 detections attributed \(90.0%\); 100 outside every polygon\. Boundaries: indonesia-38-provinces-97f23f73/)).toBeInTheDocument();
    expect(screen.getByText(/never forced into a province/)).toBeInTheDocument();
    expect(last("/api/regions/provinces").get("rank_by")).toBe("detections");
  });
  it("rank by FRP switches the request and the displayed unit", async () => {
    mock(); wrap(<RegionalPage />);
    await screen.findByLabelText("Province ranking");
    await userEvent.selectOptions(screen.getByLabelText("Rank by"), "frp");
    await waitFor(() => expect(last("/api/regions/provinces").get("rank_by")).toBe("frp"));
    expect((await screen.findAllByText("3,000.4 MW")).length).toBeGreaterThan(0);
  });
  it("missing boundaries: explains how to enable them instead of showing a fake ranking", async () => {
    mock({ "/api/regions/provinces": { ...provs, boundary_status: "missing", provinces: [], coverage: { provinces: 0, attributed: 0, unmatched: 0, pending: 5, total: 5 } } });
    wrap(<RegionalPage />);
    expect(await screen.findByText("Province boundaries are not loaded")).toBeInTheDocument();
    expect(screen.getByText(/scripts\.fetch_boundaries --accept-terms/)).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: /Top provinces/ })).toBeNull();
  });
  it("no attributed detections: says how many fell outside polygons", async () => {
    mock({ "/api/regions/provinces": { ...provs, provinces: [], coverage: { provinces: 0, attributed: 0, unmatched: 7, pending: 0, total: 7 } } });
    wrap(<RegionalPage />);
    await userEvent.click(screen.getByRole("button", { name: "All areas" }));
    expect(await screen.findByText("No attributed detections for these filters")).toBeInTheDocument();
    expect(screen.getByText("7 detection(s) lie outside every province polygon.")).toBeInTheDocument();
  });
  it("error and malformed-but-200 responses show an error state instead of crashing", async () => {
    mock({ "/api/regions/provinces": 500 });
    const { unmount } = wrap(<RegionalPage />);
    expect(await screen.findByText("Could not load provinces")).toBeInTheDocument();
    unmount();
    mock({ "/api/regions/provinces": null });   // HTTP 200 with a JSON null body
    wrap(<RegionalPage />);
    expect(await screen.findByText("Could not load provinces")).toBeInTheDocument();
    expect(screen.getByText(/Empty or invalid response/)).toBeInTheDocument();
  });
  it("'Filter' on a province applies it to the shared filters (select + every later request)", async () => {
    mock({ "/api/facets": { satellites: ["N20"], provinces: ["Kalimantan Tengah", "Riau"] } });
    wrap(<RegionalPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Filter dashboard to Riau" }));
    await waitFor(() => expect(last("/api/regions/provinces").get("province")).toBe("Riau"));
    expect((screen.getByLabelText("Province") as HTMLSelectElement).value).toBe("Riau");
  });
  it("settings page reports the boundary status read-only", async () => {
    const health = { api: { status: "ok" }, database: { status: "ok", observation_count: 1 },
      firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: null, ingest_running: false },
      observations: { latest_acquisition_utc: null, age_minutes: null, freshness: "no_data", stale_after_minutes: 360 },
      data_status: { state: "never_ingested", ingest_failed: false, never_succeeded: true, observation_stale: false, ingest_overdue: false, last_success_age_minutes: null },
      scheduler: { enabled: false, running: false, interval_minutes: 15, ticks: 0, last_tick_at: null, last_result: null, last_error: null, note: "disabled" },
      provinces: { status: "ok", version: "indonesia-38-provinces-97f23f73", features: 38, snap_km: 0, repaired_geometries: 2, rows_pending: false } };
    mock({ "/api/health": health }); const { unmount } = wrap(<AppShell />);
    await userEvent.click(screen.getByRole("button", { name: /Settings/ }));
    expect(await screen.findByText("Loaded: 38 provinces · indonesia-38-provinces-97f23f73 · strict point-in-polygon")).toBeInTheDocument();
    unmount();
    mock({ "/api/health": { ...health, provinces: { ...health.provinces, status: "missing", version: null, features: 0 } } }); wrap(<AppShell />);
    await userEvent.click(screen.getByRole("button", { name: /Settings/ }));
    expect(await screen.findByText("Unavailable (missing)")).toBeInTheDocument();
  });
});


describe("about page explains what near-real-time means", () => {
  it("separates the ticking clock, status polling, scheduled ingest and NASA publication", async () => {
    mock({ "/api/health": { api: { status: "ok" }, database: { status: "ok", observation_count: 1 }, firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: null, ingest_running: false },
      observations: { latest_acquisition_utc: null, age_minutes: null, freshness: "no_data", stale_after_minutes: 360 },
      data_status: { state: "no_data", ingest_failed: false, never_succeeded: false, observation_stale: false, ingest_overdue: false, last_success_age_minutes: 1 },
      scheduler: { enabled: false, running: false, interval_minutes: 15, ticks: 0, last_tick_at: null, last_result: null, last_error: null, note: "disabled" } } });
    wrap(<AppShell />);
    await userEvent.click(screen.getByRole("button", { name: /About & Methodology/ }));
    expect(screen.getByText(/ticks every second and is only a clock/)).toBeInTheDocument();
    expect(screen.getByText(/an attempt is not proof that new observations arrived/)).toBeInTheDocument();
    expect(screen.getByText(/A detection is never the moment a fire started/)).toBeInTheDocument();
    expect(screen.getByText("Delayed")).toBeInTheDocument();      // the states list on the same page includes the new state
  });
});
