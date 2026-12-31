# Geographic data: sources, licences, versions, hashes and checks (P3.2a.1)

Written 2026-11-02. **No dataset is in the release ZIP** (`docs/` holds only the metric reports; `backend/geo/real_world_sets.py` holds points and labels). The reference files were kept in a temporary sandbox directory and are not part of the project. Labels: OFFICIAL, SECONDARY, MEASURED, ESTIMATED, UNKNOWN, NOT VERIFIED.

## A. Natural Earth (rough reference for land and country; **not** an administrative boundary and **not** ground truth)
| Item | Value |
|---|---|
| Official site | `https://www.naturalearthdata.com/` (pages read 2026-11-02: About, Terms of Use, Downloads, 1:10m Cultural Vectors) |
| **Licence** | **OFFICIAL.** The official Terms of Use state that all versions of Natural Earth raster and vector data are in the public domain, that no permission is needed and that crediting the authors is unnecessary (a citation such as "Made with Natural Earth." is suggested). The same text is in `LICENSE.md` of the official GitHub repository at tag v5.1.1. Redistribution: allowed by that licence; **not done** (nothing is bundled). The terms also note that a few themes use third-party data (Washington Post, JRC, XNR, IMA) under licences for building a world base map; the layers used here (admin-0, admin-1, land, populated places) are not among the themes named there, **but this was not checked per layer: NOT VERIFIED** |
| Release version | Official downloads page, 1:10m cultural: **admin-0 countries 5.1.1**, **admin-1 states and provinces 5.1.1**, **populated places 5.1.2** (all MEASURED from the page). Land 10m / 50m and admin-0 50m were taken from the repository tag 5.1.1 |
| **Where the bytes came from** | The official download host (`naciscdn.org`, hosted on AWS per the site) and the site's own download path **could not be resolved from the sandbox** (DNS failure, MEASURED). The files were therefore downloaded from the **official GitHub repository** `github.com/nvkelso/natural-earth-vector` (the project repository linked from the site) at the tags below, directory `geojson/` (the project's GeoJSON conversion). **Byte equality with the shapefile zips of the official CDN is NOT VERIFIED**; the geometry content is what the evaluation used |
| Tags (commit) | `v5.1.1` = `9380cca83db5f9aef52d5e762765100745f84b27` (file `VERSION` reads 5.1.1); `v5.1.2` = `f1890d9f152c896d250a77557a5751a93d494776`; `v5.0.0` = `b70b7b8766c3c83d5f5145cb6f1c93921d383d3f` |
| **Download date** | 2026-11-02 (UTC 21:06 to 21:07) |
| CRS / datum / resolution | GeoJSON with a `crs` member `urn:ogc:def:crs:OGC:1.3:CRS84` (lon/lat WGS84); the datum is whatever Natural Earth states (WGS84): **no independent check**. Scales 1:10,000,000 and 1:50,000,000 (the site's own statement) |
| Storage | temporary directory only; never in the project tree or the ZIP |

### SHA-256 of the original files (MEASURED)
| File | Layer / version | SHA-256 |
|---|---|---|
| `ne511/ne_10m_admin_0_countries.geojson` | admin-0 countries 10m, 5.1.1 | `239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255` |
| `ne511/ne_50m_admin_0_countries.geojson` | admin-0 countries 50m, 5.1.1 | `3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb` |
| `ne511/ne_10m_admin_0_countries_idn.geojson` | admin-0 countries 10m, Indonesia point-of-view variant, 5.1.1 | `cc5292e1082cdeaa8b92d3314faf89cb0f0b7d5ac4808c72fd7b6efdd3886249` |
| `ne500/ne_10m_admin_0_countries.geojson` | admin-0 countries 10m, 5.0.0 | `9220db407a840506e1d14cf9d6bcc17f7a7a63309e3db98f1422865b4b8b6f66` |
| `ne511/ne_10m_admin_1_states_provinces.geojson` | admin-1 10m, 5.1.1 | `22d0e3ad85eb3e27f17cabf8ba2d50e554fbc27a87796ff891d958185da62fb5` |
| `ne511/ne_10m_land.geojson` | land 10m, 5.1.1 | `1ac90796408bc6ad6911d69448485d3c4dbf2190370080368a09976e1c9f7416` |
| `ne511/ne_50m_land.geojson` | land 50m, 5.1.1 | `e874b27a51d146452be360cafb3cc50c86001074a67d534113e6534682f9826b` |
| `ne512/ne_10m_populated_places.geojson` | populated places 10m, 5.1.2 | `9b8e3de09048ef00dfc70357dbb9fa324493f214b5e0ae4daf1aa79a8d10116b` |

### Checks (MEASURED; equal-area km2 on the authalic sphere; tool: `geo/geometry_validation.py` and ad-hoc shapely)
| Check | NE 10m 5.1.1 | NE 10m 5.0.0 | NE 50m 5.1.1 | NE 10m Indonesia POV |
|---|---|---|---|---|
| features | 258 | 258 | 242 | 246 |
| invalid features | EGY (EGY; none in the region) | EGY | none | EGY |
| Indonesia area (km2) / parts | 1,888,145 / 264 | 1,888,145 / 264 | 1,872,159 / 133 | 1,888,145 / 264 |
| Indonesia parts under 100 / 10 / 1 km2 | 119 / 12 / 5 | same | 19 / 0 / 0 | same |
| Indonesia vertices | 19,564 | 19,564 | 3,717 | 19,564 |
| overlap with / distance to Papua New Guinea | 0.0 km2 overlap, 0 m apart | same | 0.0 km2 overlap, 0 m apart | same |
| ... Timor-Leste | 0.0 km2 overlap, 0 m apart | same | 0.0 km2 overlap, 0 m apart | same |
| ... Malaysia | 0.0 km2 overlap, 0 m apart | same | 0.0 km2 overlap, 0 m apart | same |
| ... Brunei / Philippines / Australia | 36.5 / 91.4 / 132.0 km, no overlap | same | 44.4 / 190.9 / 166.8 km | same |

* **No overlap and no gap along the land borders** (PNG, Timor-Leste, Malaysia touch Indonesia at distance 0, overlap 0): Natural Earth draws one shared line.
* **Version difference 5.0.0 to 5.1.1:** the Indonesia polygon is **identical** (symmetric difference 0.0 km2). **Point-of-view variant (Indonesia) versus default:** the Indonesia polygon is **identical** (0.0 km2); the variants differ elsewhere in the world, which this work did not examine.
* **Resolution difference:** 10m has 40,977 km2 of Indonesian land that 50m lacks, and 50m has 24,991 km2 that 10m lacks (coastlines are generalised differently, not just smoothed). 50m has 133 parts (none under 10 km2) against 264 for 10m.
* **Land layer versus admin-0 in the region (94-142E, 12S-8N):** 2,438,020 km2 of land, of which 3,833 km2 belongs to no admin-0 polygon (not investigated); no admin-0 area lies outside the land layer.
* **Small islands and coastline:** 10m keeps 264 Indonesian parts, 12 under 10 km2; **it is a 1:10,000,000 product, not a coastline survey**: islets and the exact shoreline are generalised. Whether it is adequate for classification is one of the open decisions.
* **Admin-1 (10m 5.1.1), Indonesia:** 33 features (33 provinces: the pre-2012 / pre-2022 structure, no Kalimantan Utara, Papua Selatan, Papua Tengah, Papua Pegunungan, Papua Barat Daya); names resolve through `province_codes` ({'EXACT_OFFICIAL': 30, 'ALIAS': 3}); no invalid geometry; no overlap; **its union equals the admin-0 Indonesia polygon** (0.0% uncovered, 0.0% outside), i.e. it has no coverage gaps by construction.
* **Populated places (5.1.2):** 105 Indonesian, 23 Papua New Guinean, 32 Malaysian, 1 Timor-Leste, 1 Brunei places, with country and first-level administrative names as attributes. Their coordinates are Natural Earth's own (SECONDARY).

## B. The legacy province boundary file
* **The user's local copy: NOT AVAILABLE** in this sandbox or in any attachment of this session (searched by exact path and by the documented name only; no substitute was looked for by guessed name).
* **Upstream copy (separate source, labelled as such):** the upstream URL **documented in `backend/data/boundaries/README.md`** (`github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces`, `GeoJSON/indonesia-38-provinces.geojson`) was fetched on 2026-11-02 into a temporary directory. Its SHA-256 is `97f23f738c7aa66836b971d76381c009a34c6aaefe9c982e85f060e678402027`, **equal to the value pinned in the repository**. A matching hash shows the bytes are the same file that was pinned; **it proves neither the producer nor the licence.** Upstream HEAD at fetch time: `80aa4a90ac7eef5136eaa2b551b6aa5d198be27d`.
* **Licence / provenance: UNKNOWN.** The repository states CC BY 4.0, but its `DATA_LICENSE.md` warns that the geometry may derive from third-party sources and refers to a `SOURCE.md` that was not found (as recorded in P3.1). **Treated as not redistributable; not bundled.**
* **Checks (MEASURED):** 38 features, 2,673 vertices, no `crs` member (WGS84 assumed), names {'EXACT_OFFICIAL': 37, 'ALIAS': 1} -> 38 distinct codes through the mapping; **2 invalid geometries** (Papua Barat and Maluku, self-intersections), repaired by `make_valid` with an area change of -0.00545% and -0.00493% (by `buffer(0)`: -0.00272% and -0.00247%); no overlap above 0.01 km2; **its `KODE_PROV` disagrees with the mapping for 4 provinces** (Papua Tengah 91 vs 94, Papua Selatan 91 vs 93, Papua Barat Daya 92 vs 96, Papua Pegunungan 91 vs 95). Against Natural Earth 10m Indonesia: **2.772% of the land is not covered by any province** and **2.059% of the province area lies outside Natural Earth land** (the same order as P3.1's 2.8% and 2.1%). The validator on the file: `PASS` with warnings (invalid geometries; duplicate codes in the file).

## C. Other sources
| Source | Status |
|---|---|
| geoBoundaries (gbOpen, `wmgeolab/geoBoundaries`) | **NOT AVAILABLE.** The files are Git LFS objects; the LFS host (`media.githubusercontent.com`) is blocked from the sandbox (MEASURED: only the 130-byte pointer files can be read). Licence per file **NOT VERIFIED** in this work. Not used |
| BIG (Badan Informasi Geospasial) provincial layer | **NOT OBTAINED.** No written confirmation of terms (as in P3.1); not used |
| BPS regional boundaries | **NOT OBTAINED** (terms UNKNOWN); not used |
| GADM | not downloaded (licence forbids redistribution and commercial use without permission; host not reachable from the sandbox) |
| Independent survey, gazetteer with administrative parent, or OpenStreetMap extract | **NOT AVAILABLE**: no legal, accessible, independent source was reachable from the sandbox. **The independent ground truth that would justify a "pass" does not exist in this work** |

## D. Source classification used in the reports
* **OFFICIAL:** Natural Earth's licence text and version statements (read on its own site).
* **SECONDARY:** Natural Earth data used as rough reference and as attribute truth; the legacy file (provenance unverified); the Kemendagri codes of `province_codes`.
* **Rough reference:** Natural Earth land / countries at 1:10m and 1:50m.
* **ESTIMATED:** coordinates of the documented cases typed from general knowledge.
* **UNKNOWN / not available:** independent ground truth; licences of the legacy file and of geoBoundaries; BIG and BPS terms.

## E. Conflicts between sources (recorded, not resolved silently)
| Conflict | Evidence | How the engine / report treats it |
|---|---|---|
| Legacy province polygons versus Natural Earth foreign land | in the foreign-side border bands, 50 of 90 development points (PNG 26, Timor-Leste 17, Malaysia 7) lie inside a legacy province polygon although Natural Earth says foreign land | `COASTAL_AMBIGUOUS(border_disagreement)`, never an Indonesian class (MEASURED, config C0) |
| Legacy (38 provinces) versus Natural Earth admin-1 (33) | 11.3% of development cases change class between the two layer sets, 94 change province code (not decomposed further; 32 of the class changes are `IDN_LAND_NEAR_PROVINCE -> IN_PROVINCE`) | reported as sensitivity; edition SETS in the truth |
| Natural Earth place attribute versus polygon | **Bekasi**: the attribute says `Jakarta Raya` (31), the legacy polygon says West Java (32). The author's assessment is that Bekasi is in West Java, **NOT VERIFIED against an official source** | the case stays in the frozen acceptance set; the one false province in the acceptance run is this case and is reported as a probable truth error, not as an engine error |
| Natural Earth 10m versus 50m land | 40,977 km2 only in 10m, 24,991 km2 only in 50m | sensitivity analysis (results document, section 8) |
