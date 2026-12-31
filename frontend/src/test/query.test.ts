import { describe, expect, it } from "vitest";
import { buildQuery, DEFAULT_FILTERS } from "../filters/query";
import { FRP_BUCKETS, frpBucket, frpColorExpression } from "../map/buckets";
import { buildPopup } from "../map/popup";

const asOf = new Date("2026-08-28T12:00:30.123Z");

describe("buildQuery", () => {
  it("defaults to Indonesia and omits scope for all areas", () => {
    expect(DEFAULT_FILTERS.scope).toBe("indonesia");
    expect(new URLSearchParams(buildQuery(DEFAULT_FILTERS, asOf)).get("scope")).toBe("indonesia");
    expect(new URLSearchParams(buildQuery({ ...DEFAULT_FILTERS, scope: "all" }, asOf)).has("scope")).toBe(false);
  });
  it("anchors the relative window at asOf (UTC, no millis)", () => {
    expect(buildQuery({ range: "24h", satellite: "", confidence: "", from: "", to: "", province: "", scope: "all" as const }, asOf)).toBe("start=2026-08-27T12%3A00%3A30Z");
    expect(buildQuery({ range: "3d", satellite: "", confidence: "", from: "", to: "", province: "", scope: "all" as const }, asOf)).toContain("start=2026-08-25T12%3A00%3A30Z");
    expect(buildQuery({ range: "7d", satellite: "", confidence: "", from: "", to: "", province: "", scope: "all" as const }, asOf)).toContain("start=2026-08-21T12%3A00%3A30Z");
  });
  it("includes only non-empty filters", () => {
    const q = new URLSearchParams(buildQuery({ range: "3d", satellite: "N20", confidence: "h", from: "", to: "", province: "", scope: "all" as const }, asOf));
    expect([q.get("satellite"), q.get("confidence")]).toEqual(["N20", "h"]);
    expect(new URLSearchParams(buildQuery({ range: "3d", satellite: "", confidence: "", from: "", to: "", province: "", scope: "all" as const }, asOf)).has("satellite")).toBe(false);
  });
});

describe("FRP buckets (legend and map share one table)", () => {
  it("classifies boundaries", () => {
    expect(frpBucket(0)?.label).toBe("< 10");
    expect(frpBucket(9.99)?.label).toBe("< 10");
    expect(frpBucket(10)?.label).toBe("10 – 50");
    expect(frpBucket(100)?.label).toBe("≥ 100");
    expect(frpBucket(5000)?.label).toBe("≥ 100");
    expect(frpBucket(null)).toBeNull();
    expect(frpBucket(NaN)).toBeNull();
  });
  it("paint expression thresholds equal bucket lower bounds", () => {
    const step = (frpColorExpression[3] as unknown[]);
    expect(step.slice(2)).toEqual([FRP_BUCKETS[0].color, 10, FRP_BUCKETS[1].color, 50, FRP_BUCKETS[2].color, 100, FRP_BUCKETS[3].color]);
  });
});

describe("popup", () => {
  it("shows only present fields and never injects HTML", () => {
    const el = buildPopup({ time_utc: "2026-08-27T23:30:00Z", frp: null, confidence: "h", satellite: "N20", instrument: "<img src=x onerror=alert(1)>", source: "VIIRS_NOAA20_NRT" }, 113.6, -2.1);
    expect(el.textContent).toContain("27 Aug 2026 23:30 UTC");
    expect(el.textContent).toContain("28 Aug 2026 06:30 WIB");
    expect(el.textContent).toContain("-2.1000, 113.6000");
    expect(el.textContent).toContain("High");
    expect(el.textContent).not.toContain("FRP"); // null FRP is not displayed or invented
    expect(el.querySelector("img")).toBeNull();
    expect(el.textContent).toContain("not a verified fire perimeter");
  });
  it("shows FRP in MW when present", () => {
    expect(buildPopup({ frp: 42.6 }, 1, 2).textContent).toContain("42.6 MW");
  });
});

describe("buildQuery: extended ranges and custom WIB dates", () => {
  const f = (o: object) => ({ range: "custom" as const, satellite: "", confidence: "" as const, from: "", to: "", province: "", scope: "all" as const, ...o });
  const q = (x: ReturnType<typeof f>) => Object.fromEntries(new URLSearchParams(buildQuery(x, asOf)));
  it("30d adds a start; 'all' sends no time bounds", () => {
    expect(q({ ...f({}), range: "30d" } as never).start).toBe("2026-07-29T12:00:30Z");
    const all = q({ ...f({}), range: "all" } as never);
    expect(all.start).toBeUndefined();
    expect(all.end).toBeUndefined();
  });
  it("custom range = [from 00:00 WIB, day after 'to' 00:00 WIB) expressed in UTC", () => {
    expect(q(f({ from: "2026-08-27", to: "2026-08-28" }))).toEqual({ start: "2026-08-26T17:00:00Z", end: "2026-08-28T17:00:00Z" });
  });
  it("single-day custom range covers exactly 24 h", () => {
    expect(q(f({ from: "2026-08-28", to: "2026-08-28" }))).toEqual({ start: "2026-08-27T17:00:00Z", end: "2026-08-28T17:00:00Z" });
  });
  it("reversed or missing dates are clamped, never sent reversed", () => {
    const r = q(f({ from: "2026-08-28", to: "2026-08-20" }));
    expect(r.start < r.end).toBe(true);
    expect(r.end).toBe("2026-08-28T17:00:00Z");
    const d = q(f({}));
    expect(d.start < d.end).toBe(true);
  });
  it("garbage dates fall back safely", () => {
    expect(q(f({ from: "yesterday", to: "x" })).start < q(f({ from: "yesterday", to: "x" })).end).toBe(true);
  });
});

describe("province in query and popup", () => {
  it("province is sent only when selected", () => {
    const base = { range: "3d" as const, satellite: "", confidence: "" as const, from: "", to: "", scope: "all" as const };
    expect(new URLSearchParams(buildQuery({ ...base, province: "", scope: "all" as const }, asOf)).has("province")).toBe(false);
    expect(new URLSearchParams(buildQuery({ ...base, province: "Kalimantan Tengah" }, asOf)).get("province")).toBe("Kalimantan Tengah");
  });
  it("popup lists the province only when present", () => {
    expect(buildPopup({ province: "Riau" }, 101, 0.5).textContent).toContain("Riau");
    expect(buildPopup({ province: null }, 101, 0.5).textContent).not.toContain("Province");
  });
});
