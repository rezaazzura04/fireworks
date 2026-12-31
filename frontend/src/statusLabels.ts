import type { DataState, SourceBasis } from "./api/health";

export const STATE_LABEL: Record<DataState, string> = {
  fresh: "Fresh", delayed: "Delayed", stale: "Stale", ingest_failed: "Ingest failed", never_ingested: "Never ingested",
  degraded: "Partial source failure", no_data: "No observations",
};
export const STATE_TONE: Record<DataState, "ok" | "warn" | "error" | "neutral"> = {
  fresh: "ok", delayed: "warn", stale: "warn", ingest_failed: "error", never_ingested: "warn", degraded: "warn", no_data: "neutral",
};
export const STATE_HELP: Record<DataState, string> = {
  fresh: "Newest satellite observation is within the freshness threshold.",
  delayed: "Newest satellite observation is older than the delayed threshold but not yet stale. Satellites pass in bursts, so this can be a normal gap between overpasses.",
  stale: "Newest satellite observation is older than the threshold. Ingest itself may be fine; satellites pass over in bursts.",
  ingest_failed: "The last ingest attempt failed. Data shown is the last good data.",
  never_ingested: "No ingest has ever completed successfully.",
  degraded: "The last ingest succeeded for some sources but not all.",
  no_data: "Ingest works but no observation is stored yet.",
};

/** Plain-language note for the products the overall result rests on. Only the cases that need an explanation have one. */
export const BASIS_NOTE: Partial<Record<SourceBasis, string>> = {
  all_retired: "Every configured product is declared retired (SOURCE_RETIREMENTS), so no product is being relied on. Any data shown is whatever retired products still delivered.",
  active_failed: "None of the active products succeeded in its last attempt. Data shown is the last good data.",
  not_attempted: "No active product has been fetched yet.",
  no_sources_configured: "No product is configured.",
};
