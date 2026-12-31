import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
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
import { ThemeProvider } from "../theme/ThemeProvider";

const health = {
  api: { status: "ok" }, database: { status: "ok", observation_count: 1 },
  firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: "2026-08-28T00:15:00Z", ingest_running: false },
  observations: { latest_acquisition_utc: "2026-08-28T00:00:00Z", age_minutes: 10, freshness: "recent", stale_after_minutes: 360 },
  data_status: { state: "fresh", ingest_failed: false, never_succeeded: false, observation_stale: false, ingest_overdue: false, last_success_age_minutes: 3 },
  scheduler: { enabled: true, running: true, interval_minutes: 15, ticks: 2, last_tick_at: null, last_result: "ok", last_error: null, note: null },
};
beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () =>
    url.startsWith("/api/health") ? health : url.startsWith("/api/points") ? { type: "FeatureCollection", features: [], meta: { total: 0, returned: 0, truncated: false, limit: 1 } }
    : url.startsWith("/api/summary") ? { detections: 0, high_confidence: 0, frp_sum_mw: 0, frp_missing_count: 0 } : url.startsWith("/api/facets") ? { satellites: [] }
    : { total: 0, items: [], meta: { export_max_rows: 1000 } } }) as Response));
});
const shell = () => render(<ThemeProvider><FilterProvider><AppShell /></FilterProvider></ThemeProvider>);
const aside = () => document.querySelector("aside.sidebar") as HTMLElement;

describe("map-first dashboard", () => {
  it("shows the count, age and empty-window guidance before three KPI cards", async () => {
    shell();
    const headline = await screen.findByLabelText("Detection overview");
    await waitFor(() => expect(headline).toHaveTextContent("0 detections"));
    expect(headline).toHaveTextContent(/old/);
    expect(headline).toHaveTextContent(/longer time range/i);
    const map = screen.getByLabelText("Hotspot map of Indonesia");
    const kpi = screen.getByLabelText("High confidence");
    expect(map.compareDocumentPosition(kpi) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(document.querySelectorAll(".kpi")).toHaveLength(3);
    expect(screen.getByLabelText("Top five provinces")).toBeInTheDocument();
  });

  it("falls back to all areas and explains unavailable province attribution", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () =>
      url.startsWith("/api/health") ? health : url.startsWith("/api/summary")
        ? { detections: 5, high_confidence: 0, frp_sum_mw: 0, frp_missing_count: 0, provinces_attributed: null, provinces_unavailable_reason: "boundaries missing" }
        : url.startsWith("/api/points") ? { features: [], meta: { total: 0, returned: 0 } }
        : url.startsWith("/api/facets") ? { satellites: [] } : { provinces: [] } }) as Response));
    shell();
    await waitFor(() => expect(screen.getByRole("button", { name: "Indonesia" })).toBeDisabled());
    expect(screen.getByRole("button", { name: "All areas" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Indonesia unavailable: boundaries missing/)).toBeInTheDocument();
  });

  it("shows scoped counts, raw unmatched and pending counts, and the top-five query", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      const scoped = new URLSearchParams(url.split("?")[1]).get("scope") === "indonesia";
      const body = url.startsWith("/api/health") ? health
        : url.startsWith("/api/summary") ? { detections: scoped ? 3 : 5, high_confidence: 1, frp_sum_mw: 10, frp_missing_count: 0,
          provinces_attributed: 1, province_coverage: { attributed: 3, unmatched: 1, pending: 1 } }
        : url.startsWith("/api/points") ? { features: [], meta: { total: 3, returned: 0 } }
        : url.startsWith("/api/regions/provinces") ? { boundary_status: "ok", provinces: [{ province: "Riau", detections: 3 }] }
        : { satellites: [] };
      return { ok: true, json: async () => body } as Response;
    }));
    shell();
    const headline = await screen.findByLabelText("Detection overview");
    await waitFor(() => expect(headline).toHaveTextContent("3 detections"));
    expect(headline).toHaveTextContent("10 min old");
    expect(headline).toHaveTextContent("1 outside polygons");
    expect(headline).toHaveTextContent("1 pending attribution");
    expect(await screen.findByText("Riau")).toBeInTheDocument();
    const ranking = calls.find((url) => url.startsWith("/api/regions/provinces"))!;
    expect(new URLSearchParams(ranking.split("?")[1]).get("limit")).toBe("5");
    expect(new URLSearchParams(ranking.split("?")[1]).get("scope")).toBe("indonesia");
  });

  it("disables Indonesia when boundaries are missing despite historical attribution", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, json: async () =>
      url.startsWith("/api/health") ? health : url.startsWith("/api/summary")
        ? { detections: 5, high_confidence: 1, frp_sum_mw: 10, frp_missing_count: 0,
          provinces_attributed: 2, provinces_unavailable_reason: null, detections_in_indonesia: null }
        : url.startsWith("/api/points") ? { features: [], meta: { total: 0, returned: 0 } }
        : { satellites: [], provinces: [] } }) as Response));
    shell();
    await waitFor(() => expect(screen.getByRole("button", { name: "Indonesia" })).toBeDisabled());
    expect(screen.getByRole("button", { name: "All areas" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("responsive sidebar behaviour", () => {
  it("hamburger opens, X closes, scrim click closes, nav click closes and navigates", async () => {
    shell();
    expect(aside()).not.toHaveClass("sidebar-open");
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(aside()).toHaveClass("sidebar-open");
    expect(document.querySelector(".scrim")).not.toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Close navigation" }));
    expect(aside()).not.toHaveClass("sidebar-open");
    expect(document.querySelector(".scrim")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    await userEvent.click(document.querySelector(".scrim") as HTMLElement);
    expect(aside()).not.toHaveClass("sidebar-open");
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    await userEvent.click(screen.getByRole("button", { name: /Data & Export/ }));
    expect(aside()).not.toHaveClass("sidebar-open");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Data & Export");
    await waitFor(() => expect(screen.getByLabelText("Observations table")).toBeInTheDocument());
  });

  it("header shows data state, WIB times and scheduler status", async () => {
    shell();
    expect((await screen.findAllByText("Fresh")).length).toBeGreaterThanOrEqual(1); // header + status panel
    expect(screen.getByText("28 Aug 2026 07:15 WIB")).toBeInTheDocument();
    expect(await screen.findByText(/Every 15 min · last: ok/)).toBeInTheDocument();
  });
});

describe("CSS regression: sidebar buttons hidden on desktop", () => {
  const css = readFileSync(resolve(process.cwd(), "src/styles/app.css"), "utf8"); // vitest runs from frontend/
  // jsdom has no layout engine, so this guards the ROOT CAUSE statically: the hiding rule must out-rank `.btn`.
  it("hide rule uses .btn.<class> (higher specificity than .btn)", () => {
    expect(css).toMatch(/\.btn\.side-close,\s*\.btn\.menu-btn,\s*\.scrim\s*\{\s*display:\s*none;\s*\}/);
    expect(css).not.toMatch(/^\.side-close,\s*\.menu-btn/m);
  });
  it("small-screen media query re-shows them with the same specificity", () => {
    const media = css.slice(css.indexOf("@media (max-width: 1100px)"));
    expect(media).toMatch(/\.btn\.side-close,\s*\.btn\.menu-btn\s*\{\s*display:\s*inline-flex;\s*\}/);
    expect(media).toMatch(/\.scrim\s*\{\s*display:\s*block;/);
  });
  it("the generic .btn rule still exists (so the specificity guard is meaningful)", () => {
    expect(css).toMatch(/^\.btn \{ display: inline-flex;/m);
  });
});
