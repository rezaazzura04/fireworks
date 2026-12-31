import { FilterBar } from "../components/FilterBar";
import { MapPanel } from "../components/MapPanel";

export function MapPage({ latestObservationUtc }: { latestObservationUtc: string | null }) {
  return (
    <>
      <FilterBar />
      <MapPanel latestObservationUtc={latestObservationUtc} tall />
    </>
  );
}
