import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SourceStatus } from "../api/health";
import { SourceStatusTable } from "../components/SourceStatusTable";

const S = (over: Partial<SourceStatus>): SourceStatus => ({
  source: "VIIRS_SNPP_NRT", state: "stale", latest_acquisition_utc: "2026-11-02T10:00:00Z", age_minutes: 500,
  last_attempt_status: "failed", last_attempt_at: "2026-11-02T14:00:00Z", last_success_at: "2026-11-02T11:00:00Z",
  last_error: "empty response", last_rows: { fetched: 0, inserted: 0, rejected: 0 }, ...over,
});
const NOW = Date.parse("2026-11-02T14:05:00Z");

describe("per-product lifecycle label", () => {
  it("marks a retired product with the declared moment in WIB, and keeps its facts visible", () => {
    render(<SourceStatusTable sources={[S({ lifecycle: "retired", retire_at_utc: "2026-11-02T13:00:00Z" })]} fetchedAt={NOW} now={NOW} />);
    expect(screen.getByText(/Retired since/)).toBeTruthy();
    expect(screen.getByText(/Retired since 02 Nov 2026 20:00 WIB/)).toBeTruthy();         // 13:00 UTC = 20:00 WIB
    expect(screen.getByText("empty response")).toBeTruthy();                          // the last error is not hidden
    expect(screen.getByText(/failed/)).toBeTruthy();
  });
  it("says 'Retiring at' before the declared moment", () => {
    render(<SourceStatusTable sources={[S({ state: "fresh", lifecycle: "retiring", retire_at_utc: "2026-11-02T13:00:00Z" })]} fetchedAt={NOW} now={NOW} />);
    expect(screen.getByText(/Retiring at 02 Nov 2026 20:00 WIB/)).toBeTruthy();
  });
  it("shows nothing extra for an active product, or when the backend does not send lifecycle at all (older backend)", () => {
    render(<SourceStatusTable sources={[S({ source: "A", lifecycle: "active", retire_at_utc: null }), S({ source: "B" })]} fetchedAt={NOW} now={NOW} />);
    expect(screen.queryByText(/Retired since|Retiring at/)).toBeNull();
  });
});

describe("source basis note (which products the overall result rests on)", () => {
  const rows = [S({ lifecycle: "retired", retire_at_utc: "2026-11-02T13:00:00Z" })];
  it("explains the all-retired case instead of leaving a bare 'Partial source failure'", () => {
    render(<SourceStatusTable sources={rows} fetchedAt={NOW} now={NOW} basis="all_retired" />);
    expect(screen.getByRole("note").textContent).toMatch(/Every configured product is declared retired/);
  });
  it("explains that no active product succeeded, and that nothing has been fetched yet", () => {
    const a = render(<SourceStatusTable sources={rows} fetchedAt={NOW} now={NOW} basis="active_failed" />);
    expect(screen.getByRole("note").textContent).toMatch(/None of the active products succeeded/);
    a.unmount();
    render(<SourceStatusTable sources={rows} fetchedAt={NOW} now={NOW} basis="not_attempted" />);
    expect(screen.getByRole("note").textContent).toMatch(/No active product has been fetched yet/);
  });
  it("adds no note for the healthy bases, for a partial run (the table already shows which product failed), or for an older backend", () => {
    for (const basis of ["active_ok", "active_partial", undefined] as const) {
      const r = render(<SourceStatusTable sources={rows} fetchedAt={NOW} now={NOW} basis={basis} />);
      expect(screen.queryByRole("note")).toBeNull();
      r.unmount();
    }
  });
});

describe("time labelling: acquisition time is never replaced by refresh time", () => {
  const acq = S({ state: "stale", latest_acquisition_utc: "2026-11-02T10:00:00Z", age_minutes: 500 });
  it("shows the acquisition time in WIB with the zone, keeps UTC in the tooltip, and the age keeps growing while the time does not move", () => {
    const first = render(<SourceStatusTable sources={[acq]} fetchedAt={NOW} now={NOW} />);
    const cell = screen.getByText(/02 Nov 2026 17:00 WIB/);                          // 10:00 UTC = 17:00 WIB
    expect(cell.closest("td")?.getAttribute("title")).toBe("02 Nov 2026 10:00 UTC");
    expect(cell.textContent).toMatch(/8 h 20 min/);
    first.unmount();
    render(<SourceStatusTable sources={[acq]} fetchedAt={NOW} now={NOW + 3600_000} />);   // an hour later, no new data arrived
    const later = screen.getByText(/02 Nov 2026 17:00 WIB/);                          // the satellite time did NOT change
    expect(later.textContent).toMatch(/9 h 20 min/);                                  // only the age moved
  });
});
