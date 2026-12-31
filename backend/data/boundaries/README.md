> **Update 2026-10-31:** the table below predates `docs/GEOGRAPHIC_DATA_SOURCE_EVALUATION.md`, which evaluates BIG, BPS, GADM, geoBoundaries and Natural Earth against licence, structure and fit, and measures this file. Summary: no candidate is both authoritative, at the 38-province structure and cleared for redistribution; BIG / BPS terms for a province layer are **UNKNOWN**; this file's upstream licence is **UNKNOWN**; **do not bundle any boundary file**.

# Province boundary data (loaded locally; provenance and redistribution terms remain limited)

The loaded local file is `indonesia-38-provinces.geojson` with SHA-256 beginning `1147408d`. Its preserved source metadata identifies the archive as `GeoJson-Indonesia-38-Provinsi-main.zip`, copyright holder Ardian Saputra Hasibuan, and repository license MIT. The metadata says the SHP source is `geoservice.big.go.id`; permission for the underlying BIG geometry is not verified. Do not treat the file as an official boundary or assume redistribution permission.

## Option A - fetch the evaluated 38-province file (on your machine)
```
cd backend && python -m scripts.fetch_boundaries --accept-terms
```
- Source archive: `GeoJson-Indonesia-38-Provinsi-main.zip`; preserved metadata does not record a repository URL or separate repository name.
- Source metadata SHA-256: `1147408da06361773983128b36e92bb2b942bf53f4fdc97731815f0378797828`.
- Repository license in preserved metadata: **MIT**, copyright holder **Ardian Saputra Hasibuan**.
- Metadata says the SHP source is `geoservice.big.go.id`. Permission for underlying BIG geometry is **not verified**.
- Do not use repository MIT statement as proof that underlying BIG geometry may be redistributed.

- Quality (measured, 41 control points): 38 correct, 3 coastal cities 0.1-2.4 km outside the simplified polygon (unmatched, never mislabelled),
  open sea 45+ km from land (unmatched). About 2,700 vertices for the whole archipelago: approximate to a few km.

## Option B - use your own / an official file (recommended for publication)
Any GeoJSON FeatureCollection of Polygon/MultiPolygon in WGS84 lon/lat with a province-name property:
```
PROVINCE_GEOJSON=data/boundaries/your_file.geojson
PROVINCE_NAME_PROPERTY=NAME_1
```
Qualify it first: `python -m scripts.validate_boundaries data/boundaries/your_file.geojson --name-prop NAME_1`
(checks structure/CRS/validity and scores 41 known city/coast points; the expected names are the 38 current province names, so older 34-province files will visibly fail on Papua).

Changing the file or `PROVINCE_SNAP_KM` changes the recorded boundary version, and all stored rows are re-attributed automatically at the next start.

## Source evaluation log (what was checked, and how well)
Evidence levels: **fetched** = the file/page was retrieved and inspected; **documentation** = read from public documentation only; **inference** = my reasoning, not observed.

| Candidate | What was established | Verdict |
|---|---|---|
| denyherianto/indonesia-geojson-topojson-maps-with-38-provinces | **fetched** (2026-10-24): 38 unique province names, WGS84, 2 invalid geometries, about 2,700 vertices; repository states CC BY 4.0 but its `DATA_LICENSE.md` warns the geometry may derive from third-party sources and points to a `SOURCE.md` that returns 404. Measured on 41 control points: 38 correct, 0 wrong. | usable for development and analysis; **not redistributed**; provenance unverified |
| GADM 4.x | **documentation**: licence forbids redistribution without permission; the data predates the 2022 Papua splits (34 provinces) | rejected |
| geoBoundaries (gbOpen, IDN ADM1) | **documentation**: sources documented as BPS, WFP, OCHA ROAP, OpenStreetMap/Wambacher; temporal coverage 2017-2020, issued 2022-01-06; gbOpen mixes licences (ODbL, CC BY-SA) per file, attribution required, share-alike possible. The files themselves could NOT be downloaded in the evaluation environment (Git LFS host blocked), and the per-file metadata was not read. **inference**: with 2017-2020 coverage it has 34 provinces, so it should fail `validate_boundaries` (38 names required) | best-documented provenance, but outdated structure; check the licence in the file's metadata and run `validate_boundaries` before any use |
| BIG (Badan Informasi Geospasial) / BPS official administrative boundaries | **not evaluated** (no file or licence terms were obtained) | the right place to look for a publication-grade source; verify licence and run `validate_boundaries` |

The qualification tool does not care where a file comes from: whatever you choose must pass `python -m scripts.validate_boundaries <file> --name-prop <PROPERTY>`.
