import { FilterBar } from "./FilterBar";
import { ObservationTable } from "./ObservationTable";

export function DataPage() {
  return (
    <>
      <div className="page-head">
        <p>Stored VIIRS 375 m detections from NASA FIRMS. The table, the CSV export, and the dashboard all use the same filters.
          Rows are satellite detections, not confirmed fires, and counts are not numbers of fire events. The Province column comes from point-in-polygon attribution on simplified boundaries; "—" means outside every polygon (offshore or coastal) or no boundary data loaded.</p>
      </div>
      <FilterBar />
      <ObservationTable />
    </>
  );
}
