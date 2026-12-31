import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { KpiRow } from "../components/KpiRow";
import { Headline } from "../components/Headline";
import { FilterBar } from "../components/FilterBar";
import { RegionalPage } from "../pages/RegionalPage";
import { AboutPage } from "../pages/AboutPage";
import { FilterProvider } from "../filters/FilterContext";

afterEach(() => vi.restoreAllMocks());
const raw = { detections: 11, detections_in_indonesia: 8, provinces_attributed: 2,
  high_confidence: 2, frp_sum_mw: 10, frp_missing_count: 0,
  province_coverage: { attributed: 8, unmatched: 2, pending: 1 } };
function mock() {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    const scoped = new URLSearchParams(url.split("?")[1]).get("scope") === "indonesia";
    const coverage = scoped ? { attributed: 8, unmatched: 0, pending: 0, total: 8 } : { ...raw.province_coverage, total: 11 };
    const body = url.startsWith("/api/summary") ? { ...raw, detections: scoped ? 8 : 11, province_coverage: coverage }
      : url.startsWith("/api/regions/provinces") ? { boundary_status: "ok", boundary_version: "test", coverage,
        provinces: [{ rank: 1, province: "Riau", detections: 8, high_confidence: 2, frp_sum_mw: 10, share_of_detections: 1 }] }
      : { satellites: [], provinces: [] };
    return { ok: true, json: async () => body } as Response;
  }));
  return calls;
}

describe("UI polish", () => {
  it("keeps About status groups keyed and explains scopes without changing attribution", () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    render(<AboutPage />);
    expect(errors.mock.calls.filter((args) => args.some((a) => String(a).includes('unique "key"')))).toHaveLength(0);
    const scope = screen.getByRole("heading", { name: "Area scope" }).parentElement!;
    expect(scope).toHaveTextContent("Indonesia");
    expect(scope).toHaveTextContent("All areas");
    expect(scope).toHaveTextContent(/outside.*hidden/i);
    expect(scope).toHaveTextContent(/pending/i);
    expect(screen.getByText(/permission for the underlying BIG geometry is not verified/)).toBeInTheDocument();
  });

  it("shows hidden outside-polygon counts in the Indonesia province KPI", async () => {
    const calls = mock();
    render(<FilterProvider><FilterBar /><KpiRow /></FilterProvider>);
    const card = screen.getByLabelText("Provinces affected");
    expect(await within(card).findByText(/2 outside polygons hidden/)).toBeInTheDocument();
    expect(card).not.toHaveTextContent("100.0%");
    expect(card).toHaveTextContent("1 pending");
    await userEvent.selectOptions(screen.getByLabelText("Confidence"), "h");
    await waitFor(() => expect(calls.some((url) => url.startsWith("/api/summary") &&
      new URLSearchParams(url.split("?")[1]).get("confidence") === "h" && !url.includes("scope="))).toBe(true));
  });

  it("shows hidden outside counts on Regional and keeps all-area coverage honest", async () => {
    mock();
    render(<FilterProvider><RegionalPage /></FilterProvider>);
    const panel = screen.getByLabelText("Province ranking");
    expect(await within(panel).findByText(/2 outside polygons hidden/)).toBeInTheDocument();
    expect(within(panel).getByRole("status")).not.toHaveTextContent("100.0%");
    await userEvent.click(screen.getByRole("button", { name: "All areas" }));
    expect(await within(panel).findByText(/8 of 11 detections attributed \(72.7%\)/)).toBeInTheDocument();
    expect(panel).not.toHaveTextContent("outside polygons hidden");
  });

  it("emphasizes the headline number and uses English scope labels", async () => {
    mock();
    render(<FilterProvider><FilterBar /><Headline observationAgeMinutes={10} /></FilterProvider>);
    const number = await screen.findByLabelText("Detection count");
    await waitFor(() => expect(number).toHaveTextContent("8"));
    expect(number).toHaveClass("headline-count");
    const css = readFileSync("src/styles/app.css", "utf8");
    expect(css).toMatch(/\.headline-count\s*\{[^}]*font-size:\s*clamp\(32px,/);
    await userEvent.click(screen.getByRole("button", { name: "All areas" }));
    expect(screen.getByLabelText("Detection overview")).toHaveTextContent("All areas");
    expect(screen.queryByText("Semua area")).not.toBeInTheDocument();
  });
});
