import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
import { useHealth, type Health } from "../api/health";
import { AppShell } from "../components/AppShell";
import { DataFreshnessIndicator } from "../components/DataFreshnessIndicator";
import { FilterProvider } from "../filters/FilterContext";
import { ThemeProvider } from "../theme/ThemeProvider";

const T0 = new Date("2026-10-26T07:00:00Z");
const H = (count = 100, over: Partial<Health> = {}, obs: Partial<Health["observations"]> = {}): Health => ({
  api: { status: "ok" }, server_time_utc: "2026-10-26T07:00:00Z", database: { status: "ok", observation_count: count },
  firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: "2026-10-26T06:55:00Z", last_successful_ingest_at: "2026-10-26T06:55:00Z" },
  observations: { latest_acquisition_utc: "2026-10-26T06:50:00Z", age_minutes: 10, freshness: "recent", stale_after_minutes: 360, delayed_after_minutes: 180, ...obs },
  data_status: { state: "fresh", ingest_failed: false, never_succeeded: false, observation_stale: false, observation_delayed: false, ingest_overdue: false, last_success_age_minutes: 5 },
  scheduler: { enabled: false, running: false, interval_minutes: 15, ticks: 0, last_tick_at: null, last_result: null, last_error: null, note: "disabled", next_tick_at: null },
  sources: [], ...over,
});

interface Call { resolve: (v: unknown) => void; reject: (e: unknown) => void; signal?: AbortSignal; url: string }
let calls: Call[];
const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body }) as Response;
function installFetch(opts: { ignoreAbort?: boolean } = {}) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => new Promise((resolve, reject) => {
    const c: Call = { resolve, reject, signal: init?.signal ?? undefined, url };
    calls.push(c);
    if (!opts.ignoreAbort) init?.signal?.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
  })));
}
const flush = async (ms = 0) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
const respond = async (i: number, body: unknown) => { await act(async () => { calls[i].resolve(ok(body)); await vi.advanceTimersByTimeAsync(0); }); };
const healthCalls = () => calls.filter((c) => c.url.startsWith("/api/health")).length;

function Probe({ pollMs = 15_000 }: { pollMs?: number }) {
  const { state, refresh } = useHealth(pollMs);
  const txt = state.status === "ready" ? `ready|${state.data.database.observation_count}|${state.pollError ?? "-"}|${state.refreshing ? "refreshing" : "idle"}` : state.status === "error" ? `error|${state.message}` : "loading";
  return <div><span data-testid="s">{txt}</span><button onClick={refresh}>refresh</button></div>;
}
const s = () => screen.getByTestId("s").textContent;

beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(T0); localStorage.clear(); Object.defineProperty(document, "hidden", { value: false, configurable: true }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("health polling", () => {
  it("polls every interval, starting the next wait only after the previous request finished", async () => {
    installFetch(); render(<Probe />);
    expect(calls).toHaveLength(1); expect(s()).toBe("loading");
    await respond(0, H(100));
    expect(s()).toBe("ready|100|-|idle");
    await flush(14_999); expect(calls).toHaveLength(1);
    await flush(1); expect(calls).toHaveLength(2);
    await respond(1, H(101)); expect(s()).toBe("ready|101|-|idle");
    await flush(15_000); expect(calls).toHaveLength(3);
  });

  it("never stacks requests: a slow response does not trigger more polls", async () => {
    installFetch(); render(<Probe />);
    await flush(120_000);                                   // two minutes with the first request still pending
    expect(calls).toHaveLength(1);
    await respond(0, H(100)); await flush(15_000);
    expect(calls).toHaveLength(2);
  });

  it("an older response can never overwrite a newer one (manual refresh while a poll is in flight)", async () => {
    installFetch({ ignoreAbort: true }); render(<Probe />);   // a server that answers even though the client gave up
    await respond(0, H(1));
    await flush(15_000);                                      // poll #2 in flight
    fireEvent.click(screen.getByText("refresh"));             // manual refresh = request #3, supersedes #2
    await flush(0);
    expect(calls).toHaveLength(3); expect(calls[1].signal?.aborted).toBe(true);
    await respond(2, H(300));
    expect(s()).toBe("ready|300|-|idle");
    await respond(1, H(200));                                 // the OLD response arrives late
    expect(s()).toBe("ready|300|-|idle");
  });

  it("cleans up on unmount: pending request aborted, no further polling", async () => {
    installFetch(); const { unmount } = render(<Probe />);
    await respond(0, H(100)); await flush(15_000);
    expect(calls).toHaveLength(2);
    unmount();
    expect(calls[1].signal?.aborted).toBe(true);
    await flush(120_000); expect(calls).toHaveLength(2);
  });

  it("unmounting BETWEEN polls (a timer is waiting) leaves no timer behind", async () => {
    installFetch(); const { unmount } = render(<Probe />);
    await respond(0, H(100));
    await flush(5_000);                                       // the next poll is scheduled, 10 s away
    unmount();
    await flush(60_000); expect(calls).toHaveLength(1);       // a leaked timer would have fired a request
  });

  it("pauses while the tab is hidden and refreshes at once when it becomes visible", async () => {
    installFetch(); render(<Probe />);
    await respond(0, H(100));
    Object.defineProperty(document, "hidden", { value: true, configurable: true });
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    await flush(120_000); expect(calls).toHaveLength(1);       // nothing while hidden
    Object.defineProperty(document, "hidden", { value: false, configurable: true });
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    expect(calls).toHaveLength(2);
    await respond(1, H(105)); expect(s()).toBe("ready|105|-|idle");
  });

  it("a request that finishes while hidden does not schedule another poll", async () => {
    installFetch(); render(<Probe />);
    Object.defineProperty(document, "hidden", { value: true, configurable: true });
    await respond(0, H(100));
    await flush(120_000); expect(calls).toHaveLength(1);
  });

  it("a failed poll keeps the last good data, flags it, and recovers on the next poll", async () => {
    installFetch(); render(<Probe />);
    await respond(0, H(100));
    await flush(15_000);
    await act(async () => { calls[1].resolve({ ok: false, status: 503, json: async () => ({}) }); await vi.advanceTimersByTimeAsync(0); });
    expect(s()).toBe("ready|100|HTTP 503|idle");              // data still there, problem flagged (not blanked, not hidden)
    await flush(15_000); expect(calls).toHaveLength(3);       // keeps trying
    await respond(2, H(110)); expect(s()).toBe("ready|110|-|idle");
  });

  it("the first failure is an error state; malformed bodies are errors too; retry continues", async () => {
    installFetch(); render(<Probe />);
    await act(async () => { calls[0].reject(new Error("network down")); await vi.advanceTimersByTimeAsync(0); });
    expect(s()).toBe("error|network down");
    await flush(15_000); expect(calls).toHaveLength(2);
    await respond(1, null); expect(s()).toBe("error|Unexpected response from the server");
    await flush(15_000); await respond(2, H(7)); expect(s()).toBe("ready|7|-|idle");
  });

  it("manual refresh keeps showing the data (no flash back to 'loading')", async () => {
    installFetch(); render(<Probe />);
    await respond(0, H(100));
    fireEvent.click(screen.getByText("refresh")); await flush(0);
    expect(s()).toBe("ready|100|-|refreshing");
    await respond(1, H(101)); expect(s()).toBe("ready|101|-|idle");
  });
});

describe("live age, clock and sources without extra requests", () => {
  const ready = (h: Health, fetchedAt = Date.now()) => ({ status: "ready" as const, data: h, fetchedAt });

  it("the age of the newest observation keeps ticking between polls, with no network calls", async () => {
    installFetch(); render(<DataFreshnessIndicator state={ready(H())} />);
    expect(screen.getByText(/10 min old/)).toBeInTheDocument();
    await flush(60_000); expect(screen.getByText(/11 min old/)).toBeInTheDocument();
    await flush(120_000); expect(screen.getByText(/13 min old/)).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("the age is the server's age plus elapsed time, so a wrong browser clock cannot distort it", () => {
    vi.setSystemTime(new Date("2031-05-05T00:00:00Z"));       // browser clock is years off
    render(<DataFreshnessIndicator state={ready(H())} />);
    expect(screen.getByText(/10 min old/)).toBeInTheDocument();
  });

  it("shows WIB times with UTC in the tooltip, the last ingest CHECK, and says an attempt is not proof of new data", () => {
    render(<DataFreshnessIndicator state={ready(H())} now={Date.now()} />);
    expect(screen.getByText("26 Oct 2026 13:50 WIB · 10 min old")).toBeInTheDocument();
    expect(screen.getByText("26 Oct 2026 13:55 WIB · ok")).toBeInTheDocument();
    expect(screen.getByText("Last ingest check").parentElement?.getAttribute("title")).toMatch(/not proof that new satellite data arrived/);
    expect(screen.getByText("26 Oct 2026 13:50 WIB · 10 min old").parentElement?.getAttribute("title")).toBe("26 Oct 2026 06:50 UTC");
  });

  it("states: Delayed and Partial source failure have their own labels; a lost backend is flagged without hiding the last data", () => {
    const d = H(100, { data_status: { ...H().data_status, state: "delayed" } });
    const { unmount } = render(<DataFreshnessIndicator state={ready(d)} now={Date.now()} />);
    expect(screen.getByText("Delayed")).toBeInTheDocument(); unmount();
    const p = H(100, { data_status: { ...H().data_status, state: "degraded" } });
    const r2 = render(<DataFreshnessIndicator state={ready(p)} now={Date.now()} />);
    expect(screen.getByText("Partial source failure")).toBeInTheDocument(); r2.unmount();
    render(<DataFreshnessIndicator state={{ ...ready(H()), pollError: "HTTP 503" }} now={Date.now()} />);
    expect(screen.getByText("Unreachable · last data 14:00:00 WIB")).toBeInTheDocument();
    expect(screen.getByText(/10 min old/)).toBeInTheDocument();
  });
});

describe("dashboard integration", () => {
  beforeEach(() => { serverBehindMs = null; });
  const sources = [
    { source: "VIIRS_SNPP_NRT", state: "stale", latest_acquisition_utc: "2026-10-25T01:00:00Z", age_minutes: 1800, last_attempt_status: "ok", last_attempt_at: "2026-10-26T06:55:00Z", last_success_at: "2026-10-26T06:55:00Z", last_error: null, last_rows: { fetched: 0, inserted: 0, rejected: 0 } },
    { source: "VIIRS_NOAA21_NRT", state: "ingest_failed", latest_acquisition_utc: null, age_minutes: null, last_attempt_status: "failed", last_attempt_at: "2026-10-26T06:55:00Z", last_success_at: null, last_error: "FIRMS HTTP 500", last_rows: { fetched: 0, inserted: 0, rejected: 0 } },
  ];
  let health: Health; let counts: Record<string, number>; let summaryStarts: string[]; let serverBehindMs: number | null = null;
  function routedFetch() {
    counts = {}; summaryStarts = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const path = url.split("?")[0]; counts[path] = (counts[path] ?? 0) + 1;
      if (path === "/api/summary") summaryStarts.push(new URLSearchParams(url.split("?")[1]).get("start") ?? "");
      const live = () => ({ ...health, server_time_utc: new Date(Date.now() - (serverBehindMs as number)).toISOString().replace(/\.\d{3}Z$/, "Z") });  // a real server's clock keeps moving
      const body = path === "/api/health" ? (serverBehindMs === null ? health : live()) : path === "/api/points" ? { type: "FeatureCollection", features: [], meta: { total: 0, returned: 0, truncated: false, limit: 1 } }
        : path === "/api/summary" ? { detections: 5, high_confidence: 1, frp_sum_mw: 10, frp_missing_count: 0, provinces_attributed: 1, provinces_unavailable_reason: null } : { satellites: [], provinces: [] };
      return ok(body);
    }));
  }
  const mount = async () => { render(<ThemeProvider><FilterProvider><AppShell /></FilterProvider></ThemeProvider>); await flush(50); };

  it("heavy data is refetched only when the stored data changed, never on an unchanged poll", async () => {
    health = H(100); routedFetch(); await mount();
    // Five summary consumers: availability, active/raw headline, KPI values and hidden coverage.
    expect([counts["/api/health"], counts["/api/summary"], counts["/api/points"]]).toEqual([1, 5, 1]);
    await flush(15_000);                                       // unchanged poll
    expect([counts["/api/health"], counts["/api/summary"], counts["/api/points"]]).toEqual([2, 5, 1]);
    health = H(100, {}, { latest_acquisition_utc: "2026-10-26T07:05:00Z" });   // newer acquisition, same count
    await flush(15_000);
    expect([counts["/api/health"], counts["/api/summary"], counts["/api/points"]]).toEqual([3, 10, 2]);
    health = H(160, {}, { latest_acquisition_utc: "2026-10-26T07:05:00Z" });   // more rows
    await flush(15_000);
    expect([counts["/api/health"], counts["/api/summary"], counts["/api/points"]]).toEqual([4, 15, 3]);
    expect(summaryStarts[5] > summaryStarts[0]).toBe(true);    // the relative window was re-anchored to "now"
  });

  it("shows a status row per product, with its own state and error", async () => {
    health = H(100, { sources: sources as Health["sources"] }); routedFetch(); await mount();
    const table = screen.getByLabelText("Status per product");
    expect(table.textContent).toContain("VIIRS_SNPP_NRT"); expect(table.textContent).toContain("Stale");
    expect(table.textContent).toContain("VIIRS_NOAA21_NRT"); expect(table.textContent).toContain("Ingest failed"); expect(table.textContent).toContain("FIRMS HTTP 500");
  });

  it("scheduler countdown ticks locally and is corrected for a wrong browser clock", async () => {
    serverBehindMs = 3600_000;                                  // the browser clock is one hour AHEAD of the server clock
    vi.setSystemTime(new Date(T0.getTime() + serverBehindMs));
    health = H(100, { scheduler: { ...H().scheduler, enabled: true, running: true, ticks: 1, last_result: "ok", note: null, next_tick_at: "2026-10-26T07:02:00Z" } });
    routedFetch(); await mount();
    health.scheduler.next_tick_at = "2026-10-26T07:02:00Z";
    expect(screen.getByText(/^in 0(1:5\d|2:00)/)).toBeInTheDocument();   // server says "in ~2 minutes"; a naive browser-vs-server diff would say "due now"
    await flush(30_000);
    expect(screen.getByText(/^in 01:(2[89]|3[0-2])/)).toBeInTheDocument();  // ticked down locally and across two polls
    serverBehindMs = null;
  });

  it("the header clock is labelled as a local clock and ticks every second", async () => {
    health = H(100); routedFetch(); await mount();
    const clock = screen.getByText(/^WIB 14:00:0\d$/);
    expect(clock.getAttribute("title")).toMatch(/does NOT mean that new satellite data arrived/);
    await flush(5_000);
    expect(screen.getByText(/^WIB 14:00:(0[5-9]|1\d)$/)).toBeInTheDocument();
  });
});
