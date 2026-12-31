# Geographic data source evaluation (P3.1)

Written 2026-10-31. **Decision document only: no boundary dataset was added, changed or bundled, no migration was created, no application code was changed.**

## 0. Evidence labels and ground rules

| Label | Meaning |
|---|---|
| **MEASURED** | computed in this session from files in the repository, from the earlier-uploaded database snapshot, or from public-domain Natural Earth reference data. Sandbox figures; areas use an equirectangular approximation, so treat them as +/- a few percent |
| **OFFICIAL** | read in the text of an official page or regulation retrieved in this session |
| **SECONDARY** | stated by a mirror, article or documentation of a third party, not by the owner |
| **DB-SNAPSHOT** | from the `fire.db` file inside the earlier upload `FireWorks.zip` (state of 2026-10-30), **not** the live database, and without a `-wal` file |
| **UNKNOWN** | not established. Where a licence is UNKNOWN the dataset is treated as **not redistributable** |

Natural Earth 1:10m country polygons (public domain) were downloaded **for evaluation only**: they are an external yardstick, **not ground truth** (they omit small islands and generalise coasts at roughly 1:10,000,000). Nothing downloaded for this evaluation is part of the release ZIP.

## 1. Executive summary

* **No dataset was found that is at the same time (a) authoritative, (b) at the 38-province structure Indonesia has had since 2022, and (c) cleared for redistribution in a public ZIP.** That is the finding, not a gap in effort.
* **BIG** (the national mapping agency) is the authoritative *producer* of administrative-boundary geometry; **Kemendagri** (Ministry of Home Affairs) is the authority for the *codes and the legal list of regions*; BIG holds the copyright of basic geospatial information and commercial use is licensed (OFFICIAL, Perpres 11/2021). A public open-data licence and a stable download URL for a province-level layer were **not established**: redistribution **UNKNOWN**.
* **BPS** provides statistical region codes and digital maps of statistical work areas mainly on request under a data-use agreement (SECONDARY/partial reading); a province-level open boundary file and its reuse terms were **not established**: **UNKNOWN**.
* **GADM**: licence is explicit and **forbids redistribution and commercial use without prior permission** (OFFICIAL). Release 4.1 dates from July 2022, i.e. before the Papua provinces existed.
* **geoBoundaries**: aggregator with a **per-file** licence (the open release mixes CC BY, ODbL, CC BY-SA ...). Its Indonesian ADM1 layer was documented in this repository as predating 2022. Not authoritative.
* **Natural Earth**: public domain, so bundlable, but its Indonesian admin-1 layer has **33** provinces (MEASURED), so it is **not** a province reference. It *is* usable as a coarse land/country reference.
* **The boundary file used so far** (38 features, SHA-256 pinned, `CC BY 4.0` declared by the repository's README, upstream producer **UNKNOWN**) works, has two invalid geometries (repaired by the loader without material area change), non-official province codes for four provinces, and a coastline generalised to a degree that leaves a measurable share of land points unattributed.
* **The 38/41 control-point score measures coastline generalisation of three coastal cities, not geometric error, wrong CRS or wrong assignment** (section 8). Independent tests show the same pattern on small islands.
* **Recommendation:** keep *not bundling* any boundary file; adopt **BIG as the primary source of record, to be obtained by the user** after BIG confirms terms (section 10); use the current file for development only; add a **public-domain land/country mask** (Natural Earth) as the bundled reference for territorial classification (section 11); take codes from **Kemendagri**.

## 2. Candidate comparison

| | **BIG** | **BPS** | **GADM** | **geoBoundaries (gbOpen)** | **Natural Earth** | **Current repository file** |
|---|---|---|---|---|---|---|
| Nature | national mapping agency (producer of base geospatial data) | national statistics agency (statistical areas, region coding) | academic aggregator, v4.1 (16 Jul 2022) | open aggregator, country files with source metadata | public-domain cartographic dataset, 1:10m/50m/110m | 38-feature GeoJSON, upstream unknown |
| Province level | yes, within base maps (**UNKNOWN** for a ready ADM1 layer and its URL) | **UNKNOWN** for a province polygon layer; statistical-work-area maps via request | yes (pre-2022 structure, count **UNVERIFIED**; dated before the Papua splits) | yes (documented earlier as 2017-2020 vintage) | **33** provinces, MEASURED (no Kalimantan Utara, no new Papua provinces) | **38**, MEASURED |
| Already 38 provinces (2022 structure) | expected (current producer) but **UNVERIFIED** | expected but **UNVERIFIED** | **no** (release date precedes UU 14-16/2022 and 29/2022) | **no** (documented) | **no** (MEASURED: 33) | **yes** (names MEASURED), codes see section 6 |
| CRS | **UNKNOWN** (must be read from the file's metadata; do not assume) | **UNKNOWN** | WGS84 lon/lat (SECONDARY) | WGS84 lon/lat (SECONDARY) | EPSG:4326 (SECONDARY: catalogue metadata) | no `crs` member; coordinates within lon 95.2..141.0, lat -10.9..5.9 -> lon/lat degrees (MEASURED); datum **assumed** WGS84 |
| Format | **UNKNOWN** (portal services / archives) | **UNKNOWN** (ArcGIS REST services exist: `geoportal.bps.go.id`) | GeoPackage / shapefile / GeoJSON | GeoJSON / shapefile / TopoJSON (GitHub-hosted, Git LFS) | GeoJSON / shapefile | GeoJSON, 38 features, ~2.7k vertices |
| Scale / resolution | base maps of several scales (**UNKNOWN** which one a province layer derives from) | **UNKNOWN** | fine ("higher resolution than other free databases", SECONDARY) | simplified and full versions | 1:10,000,000 | coarse: 2,693 vertices for the whole archipelago (MEASURED) |
| Update frequency | periodic; boundaries not in force-of-law agreement are labelled indicative (SECONDARY) | periodic (statistical cycles) | irregular | per-release | irregular | n/a (static file) |
| Licence | BIG holds copyright of basic geospatial information; commercial use is licensed (OFFICIAL); open-data terms for a province layer **UNKNOWN** | website content under BPS copyright; boundary-file terms **UNKNOWN**; work-area maps under a data-use agreement (partial reading) | "free for academic and other non-commercial use; **redistribution or commercial use is not allowed without prior permission**" (OFFICIAL) | per file; gbOpen mixes CC BY, ODbL, CC BY-SA ...; "do not assume CC BY 4.0" (OFFICIAL-doc); IDN ADM1 file licence **UNKNOWN** | public domain (OFFICIAL terms, quoted by secondary sources) | `CC BY 4.0` declared by the repository README; **upstream licence UNKNOWN** |
| Bundle in a public ZIP | **not until BIG confirms in writing (UNKNOWN)** | **no (UNKNOWN; work-area maps: no)** | **no** | **only after reading the specific file's metadata; share-alike risk** | **yes** (attribution not required) | **not cleared (UNKNOWN provenance)** |
| Fit as province reference | best on authority, unverified on licence | unverified | fails (structure, licence) | fails (structure, licence) | fails (33 provinces) | usable for development only |

## 3. Official sources and URLs (what was actually found)

* **BIG**
  * Legal basis for ownership and use: Perpres No. 11/2021 on the management of state-owned basic geospatial information, <https://peraturan.go.id/files/ps11-2021.pdf> (OFFICIAL; my reading in this session: BIG is the copyright holder of basic geospatial information (Informasi Geospasial Dasar, IGD); "commercial use" is defined, and commercial use is channelled through licensing; article numbers were not re-verified).
  * Portal: Ina-Geoportal and the BIG site <https://www.big.go.id> exist (public reporting); **no download URL for a province-level administrative boundary layer was retrieved in this session**. BIG also publishes boundary-related releases (for example <https://www.big.go.id/uploads/content/Layanan%20Publik/Download/Rilis_Batas.pdf>, found, **not analysed**).
  * BIG regulations on geospatial data exist on <https://peraturan.bpk.go.id> (Peraturan BIG 6/2023 and 18/2021 appeared in results; **not read**).
* **Kemendagri** (authority for codes and the list of regions): Permendagri 58/2021; Kepmendagri 050-145/2022 (<https://www.kemendagri.go.id/arsip/detail/10857/...>, PDF mirrored on Wikimedia Commons), superseded by 100.1.1-6117/2022 (text on Wikisource) and, in the newest copy seen, **300.2.2-2138/2025 amended by 300.2.2-2430/2025** (SECONDARY mirrors: a regional open-data portal and <https://github.com/cahyadsn/wilayah>). The legal basis of the new Papua provinces: UU 14/2022 (Papua Selatan), 15/2022 (Papua Tengah), 16/2022 (Papua Pegunungan), 29/2022 (Papua Barat Daya).
* **BPS**: Terms of Use <https://www.bps.go.id/assets/term-of-use> (automated retrieval blocked; only search-snippet text was seen: website content is BPS copyright; **the conditions that matter for boundary files were not read**); Silastik request service <https://silastik.bps.go.id>; ArcGIS REST service <https://geoportal.bps.go.id/server/rest/services/...>; data-use agreement form <https://ppid.bps.go.id/upload/doc/Surat_Perjanjian_Penggunaan_Data_1747364632.pdf> (**read from a snippet only**). The BPS province "index map" publications are maps, not necessarily GIS files.
* **GADM**: <https://gadm.org/license.html> (OFFICIAL wording above), <https://gadm.org/data.html>.
* **geoBoundaries**: <https://www.geoboundaries.org/>; licence statements in the `geobounds` R package documentation and COPYRIGHTS file on CRAN, and the project paper (PLOS ONE 15(4): e0231866, doi:10.1371/journal.pone.0231866).
* **Natural Earth**: terms <https://www.naturalearthdata.com/about/terms-of-use/> (quoted in the QGIS-user list and library catalogues: "All versions of Natural Earth raster + vector map data ... are in the public domain"; "No permission is needed to use Natural Earth"); data used here from <https://github.com/nvkelso/natural-earth-vector>.
* **Not evaluated** (candidates for a later round): UN OCHA / HDX COD-AB Indonesia; OpenStreetMap-derived boundaries (ODbL, share-alike); regional (provincial) government portals.

## 4. Licence comparison and what it means for this project

| Question | BIG | BPS | GADM | geoBoundaries | Natural Earth |
|---|---|---|---|---|---|
| Free to download and look at | probably (portal), **UNVERIFIED** | partly | yes | yes | yes |
| Free for commercial / portfolio use | **restricted** for IGD commercial use (licensing) (OFFICIAL) | **UNKNOWN** | **no** (needs permission) | per-file | yes |
| Redistribute inside your ZIP | **UNKNOWN: treat as no** | **UNKNOWN: treat as no** | **no** | per-file, share-alike/attribution duties | **yes** |
| Needs attribution / notice | **UNKNOWN** | **UNKNOWN** | academic citation expected | yes (geoBoundaries + original source) | no (optional credit) |
| Practical consequence for a public FireWorks ZIP | cannot ship a BIG file unless BIG says so in writing | cannot ship | cannot ship | cannot ship without reading the file's licence | can ship |

A publicly downloadable file is **not** thereby redistributable. The repository therefore keeps the boundary file out of the ZIP (the release builder enforces this) and users fetch it themselves.

## 5. Geometry and CRS assessment

Of the **current** file (MEASURED): SHA-256 equals the pinned value; no `crs` member; 38 features (28 MultiPolygon, 10 Polygon); coordinates lie in lon 95.19..141.02, lat -10.93..5.91, consistent with WGS84-type degrees (the datum itself is **assumed**, not documented in the file); 2,693 vertices in total.

**Invalid geometries (2):** *Maluku* (self-intersection at lon 134.55, lat -5.65, in the Aru Islands) and *Papua Barat* (self-intersection at lon 133.98, lat -2.39). The loader repairs them with `shapely.make_valid`. MEASURED effect: area changes by about 0.003% in each, and **a point-in-polygon test on the original invalid geometry gives the same answer as on the repaired one for Dobo (Aru), Tual (Kei), Waisai, Namlea, Manokwari and Fakfak**, so the repair does not explain any miss.

**Coverage against Natural Earth land (MEASURED, approximate):** within the application's bounding box NE Indonesian land is about 1.88 million km2. About **2.8%** of it (about 52,000 km2, 1,646 pieces) is not covered by the province polygons, and the polygons extend about **2.1%** of their own area beyond NE land (they generalise coasts in both directions). **111 of 264** NE Indonesian land parts are less than 5% covered, together **0.28%** of land: almost all are small islands (99 of the 120 islands smaller than 100 km2 are uncovered).

**Distance of unattributed land points to the nearest polygon (DB-SNAPSHOT x Natural Earth):** of the unattributed observations that lie on NE Indonesian land (555, excluding the NOAA-20 burst minutes), **90% are within 3 km of a province polygon** and the median distance is 1.2 km: this is coastline generalisation, not wrong provinces.

**What the pipeline needs from a source file (SOURCE: `app/boundaries.py`):** a GeoJSON FeatureCollection of Polygon/MultiPolygon in lon/lat WGS84, one feature per province with a unique name property; any `crs` member other than WGS84 is refused; invalid geometries are repaired and reported; lookup is by STRtree with an optional distance snap in kilometres. A BIG/BPS shapefile or geodatabase would first have to be converted and reprojected **outside** the application (a documented, reproducible conversion script is part of P3.2).

## 6. Province names and codes

* The file has 38 names matching the project's `EXPECTED_PROVINCES` (MEASURED). Names follow BPS/Kemendagri spelling with one deviation worth knowing: the file says `DKI Jakarta`, `Daerah Istimewa Yogyakarta`; Natural Earth says `Jakarta Raya`, `Yogyakarta`, `Bangka-Belitung`, `Aceh`.
* **Codes: 4 of 38 are not the official ones (MEASURED against SECONDARY mirrors of the Kepmendagri tables).** `KODE_PROV` in the file is `91` for *Papua*, *Papua Pegunungan*, *Papua Selatan* and *Papua Tengah*, and `92` for *Papua Barat* and *Papua Barat Daya*, disambiguated only by a non-standard `id` (`91-A` ... `92-B`). The official two-digit codes are Papua 91, Papua Barat 92, **Papua Selatan 93, Papua Tengah 94, Papua Pegunungan 95, Papua Barat Daya 96** (SECONDARY: the `cahyadsn/wilayah` tables mirroring the Kepmendagri, and Wikipedia's list for 96). The other 32 codes equal the `id`. Consequence: the file's `KODE_PROV` cannot be used as a join key; a **name-to-code mapping table** (name normalised -> official code, with the Kepmendagri edition recorded) must be added in P3.2.
* **Administrative history to model:** 34 provinces until 2022 (Kalimantan Utara has existed since 2012), then 38 (Papua Selatan, Papua Tengah, Papua Pegunungan by UU 14-16/2022; Papua Barat Daya by UU 29/2022). Observations stored before 2022 do not exist in this application (NRT archive began October 2026), so no historical re-coding is needed *now*; a code-edition field is still required so that a future change (the 2025 Kepmendagri editions are already newer than the 2022 one) is traceable.
* Naming inconsistencies to expect when joining other sources: `DKI Jakarta` / `Jakarta Raya` / `Jakarta`; `Daerah Istimewa Yogyakarta` / `DI Yogyakarta` / `Yogyakarta`; `Kepulauan Bangka Belitung` / `Bangka-Belitung`; `Nusa Tenggara Barat` / `NTB`.

## 7. Existing application compatibility (what can be reused)

| Component | Reusable? | Notes |
|---|---|---|
| `app/boundaries.py` (loader, STRtree, `make_valid` repair, optional snap, version stamp = file stem + hash + snap) | **yes** | the version stamp already drives re-attribution; keep. Needs a land-aware snap (section 9) |
| `app/provinces.py` (`attribute_pending`, batched, atomic) | **yes** | re-attribution on version change is already safe and idempotent |
| `app/qualification.py` + `app/control_points.py` | **yes, as a smoke gate, not as an accuracy claim** | see section 8 |
| `migrations/002_province.sql` (`province`, `province_ver`) | **yes** | `province NULL` with `province_ver` set means "outside every polygon": it conflates sea, foreign land, coastal misses and omitted islands, which is what P3.2's classification must separate (additive columns, no change to these two) |
| `tests/test_boundaries*.py` | **yes** | synthetic geometries already cover the algorithms; the real-file tests are opt-in |
| `scripts/fetch_boundaries.py`, `validate_boundaries.py` | **yes** | extend with a conversion step and a provenance record |
| `data/boundaries/README.md` | **needs update** | its evaluation table pre-dates this research and states BIG/BPS as "not evaluated" |
| `/api/regions/provinces`, KPIs | unchanged | until P3.2 |

## 8. Assessment of the 38/41 control points (MEASURED, nothing adjusted)

**What the 41 are:** hand-written by the project (city coordinates plus an expected province; three flagged `coast`), one town for most provinces, **no point on Sumbawa, Aru, Kei, Tanimbar, the Natuna, Mentawai or Nias**, and the expected province was chosen by the same author as the loader. They are a smoke test, **not** an independent accuracy benchmark.

**Result on the current file:** strict mode 38 correct, **0 wrong**, 3 unmatched: *Jayapura* (2.4 km from the Papua polygon), *Ambon* (0.1 km from Maluku), *Bengkulu* (0.4 km from Bengkulu). With a 3 km snap all 41 are correct.

**Cause of the three misses:** dataset resolution (coastal city coordinates fall a few hundred metres to a few kilometres outside a generalised coastline). Excluded as causes: invalid geometry (neither polygon concerned is invalid; the two invalid ones are in Maluku/Aru and Papua Barat, and the repair makes no difference), CRS (coordinates are lon/lat degrees, the control points are lon/lat degrees), and wrong control-point assumption (no point is attributed to a *different* province: 0 wrong).

**Independent extra test, not adjusted to look good (39 author-supplied approximate town coordinates across Sumbawa, Lombok, Sumba, Flores, Timor, Alor, Rote, Papua, Maluku, Natuna, Nias, Mentawai, Sabang, Bangka-Belitung, Sangihe, Buton, Wakatobi, Selayar):** 32 correct, **0 wrong**, 7 unmatched at 0.0-4.9 km from the expected polygon: *Waisai (Raja Ampat)* 3.5 km, *Dobo (Aru)* 4.9 km, *Tual (Kei)* 2.1 km, *Namlea (Buru)* 1.7 km, *Daruba (Morotai)* 1.9 km, *Wangi-Wangi (Wakatobi)* 3.9 km, *Benteng (Selayar)* about 0 km (on the boundary). Five of the 39 coordinates lie outside Natural Earth land (Saumlaki, Ternate, Daruba, Wangi-Wangi, Benteng): either NE omits those islands or my approximate coordinates sit on the water, so those cannot be adjudicated here (an incorrect-control-point-assumption cause is **not excluded** for them).

**Per region requested:**
* **Sumbawa:** the four towns tested are attributed correctly, yet in the snapshot's Sumbawa box 150 of 670 observations are unattributed; 123 of those lie on NE land. Cause: coastline generalisation (genuine land points just outside the polygon), not an administrative gap.
* **Timor:** towns fine; 386 unattributed non-burst observations lie on **Timor-Leste** land (a foreign country, correctly unattributed) of which 14 are within 3 km of an Indonesian polygon.
* **Papua:** towns fine except coastal Jayapura (2.4 km). The bounding box reaches 141.5E, so about 796 unattributed observations (40.6% of the non-burst unattributed) are on **Papua New Guinea** land; 20 are within 3 km of an Indonesian polygon.
* **Aru / Kei / Tanimbar, Raja Ampat, small islands:** generalised or omitted islands (Dobo 4.9 km, Tual 2.1 km, Waisai 3.5 km). The self-intersection in Maluku lies in the Aru Islands but is **not** the cause (section 5).
* **Arafura Sea:** the NOAA-20 burst cluster (9,975 rows) is outside every province polygon and, per Natural Earth, 91.7% of the burst-minute rows are on no land polygon: it is not an administrative gap (see the NOAA-20 audit).

**Which unattributed observations are what (DB-SNAPSHOT x Natural Earth, 1,961 unattributed rows excluding the burst minutes):** Papua New Guinea land 40.6%, **Indonesian land 28.3%**, Timor-Leste 19.7%, not on any NE land 7.8%, Malaysia 1.9%, Australia 1.2%, Philippines 0.5%. **So "outside every province polygon" means very different things and must not be read as "water" or "foreign".**

**Attributed rows:** 99.14% fall on NE Indonesian land; 0.47% are on no NE land (polygons extending into water), 0.29% on PNG land and 0.10% on Timor-Leste land (border-adjacent generalisation).

**Flat snapping is unsafe:** among the 1,961 non-burst unattributed observations a flat 3 km snap would recover 499 of the 555 on Indonesian land (90%) but would **also attach 20 Papua New Guinea-land, 14 Timor-Leste-land and 85 not-on-land observations to Indonesian provinces** (MEASURED). Any snapping must be conditioned on an independent land mask.

## 9. Known limitations of this evaluation

1. BIG and BPS licence terms for a *province boundary layer* could not be established from the pages retrievable here (BPS terms page blocked automated access; BIG's portal terms were not located). Do not read UNKNOWN as "prohibited" or "permitted".
2. Natural Earth is generalised and its sovereignty depictions are cartographic choices; it is a yardstick, not the authority.
3. The snapshot lacks a `-wal` file (rows committed but not yet checkpointed are absent) and is a single day's state.
4. The extra control points are author-supplied approximations; five fall outside NE land.
5. No maritime-jurisdiction data was evaluated (territorial sea, EEZ, provincial sea limits). Their legal definitions are separate from administrative land polygons and must come from the responsible authorities; nothing here infers them.
6. Province polygons are administrative geometry, not a statement of sovereignty or maritime jurisdiction.

## 10. Recommended primary dataset

**BIG administrative boundaries (province level), obtained by the user, not bundled, with Kemendagri codes**, subject to three conditions that must be satisfied before it is adopted:
1. written confirmation of BIG's terms for the specific layer (use in a non-commercial portfolio application; whether derived outputs such as per-province counts may be published; whether the file may ever be redistributed);
2. the file's metadata documents CRS/datum, scale, date and the 38-province structure;
3. it passes the P3.2 qualification gate (section 12 of the design document), including the independent island and coastal tests, not only the 41 smoke points.

*Why:* BIG is the national authority for base geospatial data and the producer legally responsible for administrative boundaries within the national base map; Kemendagri defines the regions and codes. No other candidate combines authority with the current province structure.
*If BIG's terms do not allow the use:* ask for explicit permission; otherwise continue with the fallback and label every province statistic "provisional boundary".

## 11. Recommended fallback dataset

* **For province attribution (development, exploration, non-redistributed):** the **current 38-province file**, labelled exactly as what it is: provenance UNKNOWN, generalised coast, repaired geometries, non-official codes for four provinces, 41-point smoke test only. Not for publication of boundary-dependent claims.
* **For territorial classification (bundlable):** **Natural Earth 1:10m admin-0 country polygons (public domain)** as the country/land reference (it separates Indonesian land, Papua New Guinea, Timor-Leste, Malaysia, Australia, Philippines and "no land"), with its generalisation stated, and replaced by a finer land source when one with clear terms is identified.
* **Not recommended as fallbacks:** GADM (redistribution forbidden; predates 2022), geoBoundaries IDN ADM1 (predates 2022; per-file licence), Natural Earth admin-1 (33 provinces).

## 12. Migration and implementation implications (for P3.2; nothing implemented)

* Additive, nullable columns only; **no change to `province` / `province_ver`**; re-attribution is already version-driven.
* A boundary-provenance record (source, URL, retrieval date, edition, SHA-256, CRS, licence status, who approved) stored with the boundary version and exposed in `/api/health` and About.
* A reproducible **conversion script** (shapefile/GDB -> validated WGS84 GeoJSON, vertex and area report, invalid-geometry report) that is part of the repository but whose *output* is not.
* A **name-to-official-code mapping** with the Kepmendagri edition.
* Qualification upgraded from 41 smoke points to a stratified benchmark: inland, coastal, island, border, offshore; with expected classes from an independent reference (not hand-adjusted).
* The land-aware snapping rule and the territorial categories are specified in `docs/TERRITORIAL_CLASSIFICATION_DESIGN.md`.

## 13. Redistribution in future ZIP releases

| Dataset | May it be in a public ZIP? |
|---|---|
| BIG province layer | **UNKNOWN: no, until BIG confirms in writing** |
| BPS layers / work-area maps | **UNKNOWN: no** |
| GADM | **No** (redistribution needs prior permission) |
| geoBoundaries IDN ADM1 | **Only after reading that file's own licence and meeting attribution / share-alike duties; not recommended** |
| Natural Earth (admin-0 / land) | **Yes** (public domain) |
| Current 38-province file | **Not cleared** (upstream licence UNKNOWN, the README's `CC BY 4.0` is the re-distributor's statement) |

The release builder keeps excluding `backend/data/boundaries/*.geojson` and `*.json`; if Natural Earth data is bundled later it must be added deliberately (a small clipped extract, with its provenance file) and the builder's allow-list extended on purpose.

## 14. Final recommendation

1. **Do not bundle any province boundary file now.** None is cleared.
2. **Adopt BIG as the target source of record** (user-obtained) with **Kemendagri codes**, and ask BIG for the terms of the specific layer; this needs no local work from you except an e-mail or portal request, and it can be done by you at any time.
3. **Keep the current file as a development fallback** with explicit "provisional boundary" labelling and never present its coverage figures as accuracy.
4. **Bundle a small public-domain Natural Earth land/country extract** as the territorial reference in P3.2, with documented generalisation.
5. **Never snap without a land mask**, and never read "no province" as "water" or "foreign".
6. **Treat the 41 control points as a smoke test** and build an independent stratified benchmark before claiming provincial accuracy.

*Reasoning:* the evidence shows the current misses are coastline generalisation and omitted small islands (not geometry errors, CRS, or wrong assignment), that a quarter to a third of "unattributed" observations are on Indonesian land while most of the rest are on neighbouring countries' land, and that licence status, not data availability, is the binding constraint on what can ship.
