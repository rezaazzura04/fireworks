# Audit: cross-sensor pairs and Indonesia KPI (2026-12-31)

## Cross-sensor pair analysis

Analysis used a read-only copy of `backend/data/fire.db` at `.tmp/fire-analysis.db`.
The copy has 1,729 observations: 834 from `VIIRS_NOAA20_NRT` and 895 from
`VIIRS_NOAA21_NRT`. It covers 2026-11-30T03:57:00Z through 2026-12-01T07:05:00Z.

| Rule | Pair count |
|---|---:|
| Exact source-different key: UTC time + latitude + longitude | 0 |
| Distance <= 375 m and time <= 15 min | 0 |
| Distance <= 375 m and time <= 30 min | 0 |
| Distance <= 375 m and time <= 60 min | 204 |
| Distance <= 1 km and time <= 60 min | 299 |
| Distance <= 5 km and time <= 60 min | 366 |

These are candidate pairs, not proof of duplicate observations. Different satellites
can observe the same area at different overpass times. A nearby point can represent
the same persistent heat source, a different part of a fire, geolocation uncertainty,
or two independent sources. FIRMS row identity and event identity are not equivalent.
Therefore all source rows remain stored and raw detection KPI remains unchanged.

## `detections_in_indonesia` audit

The API field is defined in `backend/app/main.py` summary response as the count of
rows whose stored `province` is non-null. It is a conservative point-in-polygon KPI,
not a sovereign-land mask or confirmed-fire count. When boundary loading fails or the
file is absent, the field is `null`; raw `detections` remains present. The existing
province coverage fields still report attributed, unmatched, and pending rows.

The KPI does not change `PROVINCE_SNAP_KM` or GeoJSON. The database copy was produced
from a database whose stored attribution version is `indonesia-38-provinces-1147408d|snap3km`.
Its stored counts are:

- raw detections: 1,729
- attributed inside polygon: 1,614
- unmatched outside polygon: 115
- pending attribution: 0

Recomputing with the current GeoJSON and strict `snap_km=0` gives 1,608 inside and
121 unmatched. This difference reflects the stored `|snap3km` attribution version;
it is evidence that boundary/snap version must be shown with the KPI. No boundary or
tolerance was changed during this audit.

Coastal points can be unmatched because simplified polygons do not reach the point.
They remain outside/unmatched; the system does not guess a province. The raw KPI
still displays all 1,729 detections independently of the Indonesia KPI.

## Tests

- PASS: backend user-reported result: 1,178 passed, 12 skipped.
- PASS: frontend TypeScript check and 133 Vitest tests from the prior run.
- PASS: read-only database analysis and strict point-in-polygon recomputation.
- NOT RUN HERE: full backend suite, because the current session did not reproduce the
  user's completed run and the environment has had Windows temp/TestClient blockers.
