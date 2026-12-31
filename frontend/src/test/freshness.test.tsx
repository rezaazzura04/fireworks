import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Health } from "../api/health";
import { DataFreshnessIndicator } from "../components/DataFreshnessIndicator";
import { ErrorState } from "../components/States";
import { formatStamp } from "../format";

const base: Health = {
  api: { status: "ok" }, database: { status: "ok", observation_count: 0 },
  firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: "2026-08-28T00:15:00Z" },
  observations: { latest_acquisition_utc: "2026-08-27T10:00:00Z", age_minutes: 900, freshness: "stale", stale_after_minutes: 360 },
  data_status: { state: "stale", ingest_failed: false, never_succeeded: false, observation_stale: true, ingest_overdue: false, last_success_age_minutes: 5 },
  scheduler: { enabled: false, running: false, interval_minutes: 15, ticks: 0, last_tick_at: null, last_result: null, last_error: null, note: "disabled" },
};

describe("freshness indicator", () => {
  it("keeps ingest time and observation age separate and never says 'Live'", () => {
    render(<DataFreshnessIndicator state={{ status: "ready", data: base, fetchedAt: Date.now() }} />);
    expect(screen.getByText("Last successful ingest")).toBeInTheDocument();
    expect(screen.getByText("Latest satellite observation")).toBeInTheDocument();
    expect(screen.getByText(/15 h 0 min old/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/live/i);
  });
  it("shows unreachable backend as an alert", () => {
    render(<DataFreshnessIndicator state={{ status: "error", message: "HTTP 500" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Unreachable");
  });
  it("reports no observations honestly", () => {
    const d = { ...base, observations: { ...base.observations, latest_acquisition_utc: null, age_minutes: null, freshness: "no_data" as const } };
    render(<DataFreshnessIndicator state={{ status: "ready", data: d, fetchedAt: Date.now() }} />);
    expect(screen.getByText("No observations stored")).toBeInTheDocument();
  });
  it("error state exposes role=alert", () => {
    render(<ErrorState title="Boom" />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("formatStamp", () => {
  it("converts UTC to WIB (+7) across midnight", () => {
    expect(formatStamp("2026-08-27T23:30:00Z", "UTC")).toBe("27 Aug 2026 23:30 UTC");
    expect(formatStamp("2026-08-27T23:30:00Z", "WIB")).toBe("28 Aug 2026 06:30 WIB");
  });
});
