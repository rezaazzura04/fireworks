import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DataPage } from "../components/DataPage";
import { FilterProvider } from "../filters/FilterContext";
import type { Obs } from "../components/ObservationTable";

const obs = (i: number, over: Partial<Obs> = {}): Obs => ({
  source: "VIIRS_NOAA20_NRT", satellite: "N20", instrument: "VIIRS", acq_datetime_utc: `2026-08-28T01:${String(i).padStart(2, "0")}:00Z`,
  acq_datetime_wib: "x", latitude: -2.1 - i, longitude: 113.6, frp_mw: 10 + i, confidence: "h", daynight: "D", province: "Kalimantan Tengah", ...over,
});
let calls: string[];

function mock(total: number, items: (offset: number, limit: number) => Obs[], extra: { fail?: boolean; max?: number } = {}) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    if (url.startsWith("/api/facets")) return { ok: true, status: 200, json: async () => ({ satellites: ["N20"] }) } as Response;
    if (extra.fail) return { ok: false, status: 500, json: async () => ({}) } as Response;
    const sp = new URLSearchParams(url.split("?")[1]);
    const limit = Number(sp.get("limit")), offset = Number(sp.get("offset"));
    return { ok: true, status: 200, json: async () => ({ total, limit, offset, items: items(offset, limit), meta: { export_max_rows: extra.max ?? 1_000_000 } }) } as Response;
  }));
}
const page = (n: number, total: number) => Array.from({ length: n }, (_, i) => obs(i % 60));
const setup = () => render(<FilterProvider><DataPage /></FilterProvider>);
const last = () => new URL("http://x" + [...calls].reverse().find((c) => c.startsWith("/api/observations?"))!);
beforeEach(() => vi.unstubAllGlobals());

describe("observation table", () => {
  it("renders rows with UTC and WIB columns, labels, and the exact count", async () => {
    mock(137, (o, l) => page(Math.min(l, 137 - o), 137));
    setup();
    expect(await screen.findByText("Showing 1–25 of 137 detections")).toBeInTheDocument();
    const row = screen.getAllByRole("row")[1];
    expect(within(row).getByText("2026-08-28 01:00")).toBeInTheDocument();   // UTC
    expect(within(row).getByText("2026-08-28 08:00")).toBeInTheDocument();   // WIB = UTC+7
    expect(within(row).getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Page 1 of 6")).toBeInTheDocument();
  });

  it("missing FRP/confidence show an em dash, not 0", async () => {
    mock(1, () => [obs(0, { frp_mw: null, confidence: null })]);
    setup();
    const row = (await screen.findAllByRole("row"))[1];
    expect(within(row).getAllByText("—")).toHaveLength(2);
  });

  it("server-side pagination: next/prev change the offset, never load everything", async () => {
    mock(60, (o, l) => page(Math.min(l, 60 - o), 60));
    setup();
    await screen.findByText("Showing 1–25 of 60 detections");
    expect(last().searchParams.get("offset")).toBe("0");
    expect(screen.getByLabelText("Previous page")).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Next page"));
    await screen.findByText("Showing 26–50 of 60 detections");
    expect(last().searchParams.get("offset")).toBe("25");
    await userEvent.click(screen.getByLabelText("Next page"));
    await screen.findByText("Showing 51–60 of 60 detections");
    expect(screen.getByLabelText("Next page")).toBeDisabled();
    expect(last().searchParams.get("limit")).toBe("25");
  });

  it("changing a filter returns to page 1; page size change too", async () => {
    mock(200, (o, l) => page(Math.min(l, 200 - o), 200));
    setup();
    await screen.findByText("Showing 1–25 of 200 detections");
    await userEvent.click(screen.getByLabelText("Next page"));
    await screen.findByText("Showing 26–50 of 200 detections");
    await userEvent.selectOptions(screen.getByLabelText("Confidence"), "h");
    await screen.findByText("Showing 1–25 of 200 detections");
    expect(last().searchParams.get("confidence")).toBe("h");
    expect(last().searchParams.get("offset")).toBe("0");
    await userEvent.selectOptions(screen.getByLabelText("Rows per page"), "50");
    await screen.findByText("Showing 1–50 of 200 detections");
    expect(last().searchParams.get("limit")).toBe("50");
  });

  it("sorting: click toggles direction and sends sort/order to the server", async () => {
    mock(30, (o, l) => page(Math.min(l, 30 - o), 30));
    setup();
    await screen.findByText("Showing 1–25 of 30 detections");
    expect([last().searchParams.get("sort"), last().searchParams.get("order")]).toEqual(["time", "desc"]);
    await userEvent.click(screen.getByRole("button", { name: "FRP (MW)" }));
    await waitFor(() => expect(last().searchParams.get("sort")).toBe("frp"));
    expect(last().searchParams.get("order")).toBe("desc");
    await userEvent.click(screen.getByRole("button", { name: "FRP (MW)" }));
    await waitFor(() => expect(last().searchParams.get("order")).toBe("asc"));
    expect(screen.getByRole("columnheader", { name: "FRP (MW)" })).toHaveAttribute("aria-sort", "ascending");
  });

  it("empty state", async () => {
    mock(0, () => []);
    setup();
    expect(await screen.findByText("No observations match these filters")).toBeInTheDocument();
    expect(screen.getByText("0 detections")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("error state with retry; loading state first", async () => {
    mock(0, () => [], { fail: true });
    setup();
    expect(screen.getByText("Loading observations…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load observations");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});

describe("CSV export link", () => {
  it("uses the SAME filter query and sort as the table", async () => {
    mock(30, (o, l) => page(Math.min(l, 30 - o), 30));
    setup();
    await screen.findByText("Showing 1–25 of 30 detections");
    await userEvent.selectOptions(screen.getByLabelText("Confidence"), "h");
    await userEvent.click(screen.getByRole("button", { name: "FRP (MW)" }));
    await waitFor(() => expect(last().searchParams.get("sort")).toBe("frp"));
    const href = new URL("http://x" + screen.getByTestId("export-csv").getAttribute("href")!);
    expect(href.pathname).toBe("/api/observations/export.csv");
    for (const k of ["start", "confidence", "sort", "order"]) expect(href.searchParams.get(k)).toBe(last().searchParams.get(k));
    expect(href.searchParams.has("limit") || href.searchParams.has("offset")).toBe(false); // whole filtered set, not one page
    expect(href.searchParams.has("metadata")).toBe(false);
  });

  it("metadata checkbox adds metadata=true", async () => {
    mock(30, (o, l) => page(Math.min(l, 30 - o), 30));
    setup();
    await screen.findByText("Showing 1–25 of 30 detections");
    await userEvent.click(screen.getByLabelText(/Add metadata lines/));
    expect(screen.getByTestId("export-csv").getAttribute("href")).toContain("metadata=true");
  });

  it("is disabled (no href) for an empty result and explains why", async () => {
    mock(0, () => []);
    setup();
    await screen.findByText("No observations match these filters");
    const a = screen.getByTestId("export-csv");
    expect(a).toHaveAttribute("aria-disabled", "true");
    expect(a).not.toHaveAttribute("href");
    expect(screen.getByText("Nothing to export for these filters.")).toBeInTheDocument();
  });

  it("is disabled when the result exceeds the server export limit", async () => {
    mock(5000, (o, l) => page(Math.min(l, 5000 - o), 5000), { max: 1000 });
    setup();
    await screen.findByText("Showing 1–25 of 5,000 detections");
    expect(screen.getByTestId("export-csv")).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText(/Too many rows/)).toBeInTheDocument();
  });

  it("custom date filter flows into table and export identically", async () => {
    mock(30, (o, l) => page(Math.min(l, 30 - o), 30));
    setup();
    await screen.findByText("Showing 1–25 of 30 detections");
    await userEvent.selectOptions(screen.getByLabelText("Time range"), "custom");
    const from = await screen.findByLabelText("From (WIB date)");
    fireEvent.change(from, { target: { value: "2026-08-27" } }); // a date picker emits complete values
    await waitFor(() => expect(last().searchParams.get("start")).toBe("2026-08-26T17:00:00Z"));
    const href = new URL("http://x" + screen.getByTestId("export-csv").getAttribute("href")!);
    expect(href.searchParams.get("start")).toBe("2026-08-26T17:00:00Z");
    expect(href.searchParams.get("end")).toBe(last().searchParams.get("end"));
  });
});

describe("province column", () => {
  it("shows the province, and a dash when the point is outside every polygon", async () => {
    mock(2, () => [obs(0, { province: "Riau" }), obs(1, { province: null })]);
    setup();
    const rows = await screen.findAllByRole("row");
    expect(within(rows[0]).getByRole("columnheader", { name: "Province" })).toBeInTheDocument();
    expect(within(rows[1]).getByText("Riau")).toBeInTheDocument();
    expect(within(rows[2]).getAllByText("—")).toHaveLength(1);
  });
  it("province filter flows into table and export link identically", async () => {
    mock(30, (o, l) => page(Math.min(l, 30 - o), 30));
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      calls.push(url);
      const body = url.startsWith("/api/facets") ? { satellites: ["N20"], provinces: ["Riau"] } : { total: 30, limit: 25, offset: 0, items: page(25, 30), meta: { export_max_rows: 1000 } };
      return { ok: true, status: 200, json: async () => body } as Response;
    }));
    setup();
    await userEvent.selectOptions(await screen.findByLabelText("Province"), "Riau");
    await waitFor(() => expect(last().searchParams.get("province")).toBe("Riau"));
    const href = new URL("http://x" + screen.getByTestId("export-csv").getAttribute("href")!);
    expect(href.searchParams.get("province")).toBe("Riau");
  });
});
