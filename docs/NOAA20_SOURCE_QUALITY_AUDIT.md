# NOAA-20 source quality audit (P2, read-only)

Written 2026-10-31, **corrected 2026-10-31 (P2.1)**. Nothing in the application was changed because of this audit: no schema change, no data change, no KPI change. No request was sent to NASA.

**Corrections made in P2.1 (what was wrong, and what it says now):**
1. *Confidence vs I4 ceiling.* The first version presented "high confidence" and "I4 = 367.0 K" as identical, mathematically equal groups. That was wrong. All high-confidence rows are at 367.0 K, but **nine rows at 367.0 K are not high** (they are low). The relationship is containment with nine exceptions (F5, section 4).
2. *Live check vs snapshot.* The first version said the quoted live check had covered only 25 October observations and that it and the database rows were the same rows. Equal aggregates do not establish row-level equivalence and nothing in the files records the quoted request's window. Section 1 now states what the match establishes and what it does not.
3. *Province-attribution wording.* "Outside every province polygon" is not the same as "water" or "foreign": see F12 and `docs/GEOGRAPHIC_DATA_SOURCE_EVALUATION.md`.

## 0. How to read the evidence labels

| Label | Meaning |
|---|---|
| **SOURCE** | read directly in the code of this release (file and line given) |
| **DB-SNAPSHOT** | computed from a copy of `backend/data/fire.db` that was inside the earlier upload `FireWorks.zip` (file state of 2026-10-30, after the 15:55 WIB ingest run: 35,390 observations). It is **not** your live database, it is **not** in the release ZIP, and the assistant never touched your computer. Same numbers can be reproduced on any copy with `python -m scripts.diagnose_source_quality` |
| **USER-QUOTED** | numbers quoted in the P2 instructions as the output of one live check. The raw output is not in any file the assistant has: it is **not** an API verification by the assistant |
| **EXTERNAL** | general knowledge about the instrument or product that was **not re-checked** in this session |
| **DERIVED** | computed by formula from stored values (not stored in the database) |
| **HYPOTHESIS** | a reasoned possibility; not shown |

Synthetic tests in the repository say nothing about the real NASA distribution.

## 1. The observed anomaly

**USER-QUOTED** (one live check): SNPP 831 rows (high 53 / nominal 696 / low 82); NOAA-20 11,333 rows (9,399 / 1,212 / 722); NOAA-21 1,045 rows (47 / 842 / 156). NOAA-20 returned roughly 83% high confidence, the other two sensors 4.5-6.4%.

**What the aggregate match is.** All nine quoted numbers (three sources x total / high / nominal / low, rows only) equal, one by one, the snapshot's aggregates for rows whose *acquisition date* is 2026-10-25.

**What the match establishes:** the quoted output and the stored 25 Oct rows have the same size and the same confidence mix per source. A request that had returned 24 and 25 Oct together (as the first ingest run did: it stored both days) would have produced larger totals, so the match is *consistent with* a request whose result contained only 25 Oct acquisitions, for example a one-day request made on 25 Oct. Equality of nine independent integers by coincidence is improbable.

**What it does not establish (UNVERIFIED):**
* **Row-level equivalence.** Equal counts do not show that the same rows (coordinates, minutes, FRP) were returned. No file contains the quoted request's raw rows.
* **The request window.** The quoted run's day range, start time and area are not recorded anywhere the assistant has seen. "Only 25 Oct" is an inference from the totals, not a documented fact. It is also possible that the quoted figures were read from the database or from another aggregate rather than from a fresh API response; the files cannot tell.
* **What NASA returns today.** FIRMS may have reprocessed those NRT rows since.

The first ingest run (id 1, 2026-10-25 10:04:27Z, 23,716 rows, 0 rejected, no per-source record because that table did not exist yet) is where those rows entered the database.

## 2. Confirmed facts (DB-SNAPSHOT unless stated)

| # | Fact |
|---|---|
| F1 | NOAA-20's high-confidence share is **not persistent**. By acquisition day: 24 Oct 2.1% (3,917 rows), **25 Oct 82.9% (11,333)**, 29 Oct 2.3% (2,706), 30 Oct 3.9% (1,323). SNPP and NOAA-21 stay between 1.0% and 6.4% on every day. |
| F2 | The excess comes from **two acquisition minutes**: 04:27Z (8,111 rows) and 04:29Z (2,825) on 25 Oct hold 10,936 of NOAA-20's 11,333 rows that day (96.5%). The median minute that day holds 70 rows. |
| F3 | Without those two minutes, 25 Oct NOAA-20 looks ordinary: 397 rows, high 2.3% / nominal 95.0% / low 2.8%. Inside them: 85.9% / 7.6% / 6.5%. |
| F4 | Those rows are all flagged daytime (`D`), have low FRP (median 4.2 MW, p90 10.8, max 250.2) and an I4 brightness temperature (`bright_ti4`) with median **367.0 K**; 85.9% of them have exactly 367.0 K (9,390 rows). All other NOAA-20 rows: 2.4% at 367.0 K (204 of 8,343). SNPP 3.0%, NOAA-21 2.4%. |
| F5 | **Every high-confidence row is at I4 = 367.0 K; the converse has nine exceptions.** All sensors, all days: 10,017 high rows; 10,026 rows at 367.0 K; 10,017 rows in both groups. Among the 10,017 high rows the minimum and maximum `bright_ti4` are both 367.0 (so 10,017 of 10,017 are at 367.0 K). Among the 10,026 rows at 367.0 K, **nine are not high: all nine are low (`l`) and daytime** (SNPP 6 on 24 Oct, NOAA-21 2 on 24 and 29 Oct, NOAA-20 1 on 24 Oct). So 99.91% of the observations at 367.0 K are high, high is a *subset* of the 367.0 K group, and the two groups are **not identical**. Rows below 367.0 K are only `n` or `l`. Per source (high / at 367.0 K / both / at 367.0 K but not high): NOAA-20 9,593 / 9,594 / 9,593 / 1; NOAA-21 196 / 198 / 196 / 2; SNPP 228 / 234 / 228 / 6. No stored value lies between 366.0 K and 367.0 K: the 367.0 value is a single spike. |
| F6 | The cluster is geographically compact: 9,975 of the 10,936 rows lie in lat -11.5..-5.15, lon 133.0..134.94 (Arafura Sea / Aru-Kai area); **all 9,975 fall outside every province polygon** (attribution against the boundary file in that snapshot). The same box holds only a handful of rows per sensor on any other day in the snapshot (NOAA-20: 6, 9 and 4 rows on 24, 29 and 30 Oct; NOAA-21: 7 and 6 on 24 and 29 Oct; SNPP: 1 per day). Points are dense: 95% have a neighbour within about 550 m, against 59% for ordinary NOAA-20 hour-04 passes. |
| F7 | **No duplicate artefact:** no coordinate is shared by the two minutes; no NOAA-20 coordinate occurs at two different acquisition times anywhere in the snapshot; the UNIQUE key `(source, satellite, acq_datetime_utc, latitude, longitude)` (`migrations/001_init.sql:17`) rules out exact repeats. |
| F8 | **No labelling mix-up:** every NOAA-20 row has `satellite = N20`, every NOAA-21 row `N21`, every SNPP row `N`, instrument `VIIRS` for all (19,279 / 8,279 / 7,832 rows). |
| F9 | **Other sensors did not corroborate:** SNPP had detections at lon 129.9-141.5 at 04:10Z (135 rows) and at 05:50-05:55Z, NOAA-21 at 03:32-03:34Z and 05:12-05:18Z, yet only 1 SNPP and 0 NOAA-21 detections fall inside the cluster box on 25 Oct. (Detections show where a sensor *found* something; they do not prove which area it covered.) |
| F10 | The run that stored these rows recorded 0 rejected rows and status `ok`; the V3.1 quality gate did not exist then. |
| F11 | **DERIVED:** the approximate solar zenith angle at 04:28Z for the cluster is 14.7-32.9 degrees (median 24.8), for ordinary NOAA-20 hour-04 rows 15.5-39.9 (median 28.5). It does **not** separate the cluster from ordinary daytime detections, so it neither supports nor excludes a sun-reflection explanation (that needs the view geometry, which is not stored). |
| F12 | **EXTERNAL-DERIVED (Natural Earth 1:10m country polygons, public domain; used for evaluation only, not bundled, not ground truth):** of the 10,936 burst-minute rows, 10,023 (91.7%) lie on no Natural Earth land polygon, 720 on Indonesian land, 172 on Papua New Guinea, 15 on Timor-Leste, 6 on Australia. "On no Natural Earth land polygon" is *not* proof of open sea: a 1:10m dataset omits small islands and generalises coasts. It does support, without proving, that most of the cluster is over water. |

## 3. Source-code findings (SOURCE)

* **One parser for every product.** `parse_csv` (`app/firms_client.py:121`) has no per-satellite branch; `source` only has to be in `KNOWN_SOURCES` (`:24`). A systematic NOAA-20-only parsing mistake would have to come from the NOAA-20 CSV itself, and F1 shows that on three of four days the same code produced ordinary NOAA-20 shares.
* **Header.** A body counts as CSV only if its first line, read as a header, contains `latitude` (`:128-131`); column order is irrelevant; duplicate column names are refused (`:135-136`); the required set is `latitude, longitude, acq_date, acq_time, satellite, confidence, frp` (`:28`). `scan`, `track` and `version` are *not* required and **not stored**.
* **Confidence.** `conf = (r["confidence"] or "").strip().lower() or None` (`:159`); anything outside `{l, n, h}` (`:29`) rejects the row (`:160-161`, counted, never repaired); blank becomes `NULL`. Nothing in the pipeline recomputes or reinterprets confidence: the stored letter is the one in the CSV (existing tests: `tests/test_validation.py::test_invalid_confidence_rejected`, `::test_confidence_accepted_or_missing`). So "high" in the database means "the CSV said h".
* **Time.** `acq_date` must be `YYYY-MM-DD`, `acq_time` `HHMM`, combined as UTC with minute resolution (`:101-118`); more than one day in the future is rejected (`:117`). A single stored minute can therefore contain thousands of rows (F2); the minute is the finest time resolution kept.
* **Satellite and source.** `satellite` must match `^[A-Za-z0-9_-]{1,16}$` (`:37`) and is stored as reported; `source` is the product requested. They are stored separately and never rewritten (`tests/test_firms_data_quality.py:114`).
* **Deduplication.** `INSERT OR IGNORE` against the UNIQUE key above (`app/ingest.py:142`). The first stored row wins: a later *revision* of the same observation (changed confidence or FRP) would be ignored. Whether FIRMS revises NRT rows is **not tested**.
* **Not stored, therefore not checkable from the database:** `scan` and `track` (pixel footprint, which grows toward the swath edge), `version` (processing version), the raw CSV line, and which HTTP request returned a row.
* **Existing tests** cover the parser and validation with synthetic CSV (`tests/test_validation.py`, `tests/test_firms_data_quality.py`, `tests/test_firms_client.py`). They prove how this application treats a given text; they say nothing about what NASA sends.

## 4. What F5 does and does not mean

The stored data show that **every** high-confidence row sits at I4 = 367.0 K and that **99.91%** of the rows at 367.0 K are high; nine rows at 367.0 K are low (F5). That is a near-total, one-directional association (high is contained in the 367.0 K group), **not** an identity. EXTERNAL (not re-checked in this session): the I4 band (3.74 um) is generally documented to saturate near 367 K, so a pixel at that value is a saturated measurement; the VIIRS 375 m algorithm's confidence classes are documented in the FIRMS/VIIRS Active Fire attribute documentation.

* **Observation:** in this snapshot, being at the I4 ceiling was necessary for "high" (no exception among 10,017 rows) and nearly sufficient (nine exceptions among 10,026).
* **Hypothesis (unverified):** the algorithm assigns "high" to saturated pixels unless another test (for example the nine low-confidence exceptions suggest one) overrides it. That needs the official algorithm description; the nine exceptions are exactly where such an override would show.
* **What follows regardless:** the high-confidence *percentage* is not an independent measurement. It rises and falls with how many ceiling-value pixels a response contains, so a pass full of such pixels looks "high confidence" whether or not they are fires.

## 5. Hypotheses (your list 1-8)

| # | Explanation | For | Against / not shown | Status |
|---|---|---|---|---|
| 1 | Genuine difference in what the satellites observed (real, widespread fire) | NOAA-20 pass is real satellite output; late-October is dry season in eastern Indonesia | location is mostly open sea (F6); two other sensors found almost nothing there (F9); FRP is low (median 4.2 MW); confined to two minutes; rest of the day and the other days are ordinary | **weak, not excluded** (a very short-lived or missed-by-others event cannot be ruled out from detections alone) |
| 2 | Different acquisition-time distribution | NOAA-20's rows concentrate in two minutes | the other sensors' rows are also in short windows; time alone does not make pixels saturate | **does not explain the confidence share** |
| 3 | Different geographic sampling / density | cluster is dense (F6) | the cluster *is* the anomaly; density is a symptom | **not an independent cause** |
| 4 | Confidence classification differs between sensors | NOAA-21's low-confidence share is 12.7-14.9% on 25, 29 and 30 Oct, NOAA-20's 1.7-3.4% on its ordinary days (a modest, unexplained difference) | within each sensor "high" tracks I4 saturation (F5), the the same relationship in all three sensors | **sensor-to-sensor differences in the low/nominal split are real in the data but unexplained; they are not the anomaly** |
| 5 | CSV schema / parser interpretation | confidence is taken verbatim from the CSV | same parser for all products (3); NOAA-20 is normal on 3 of 4 days (F1); F5's containment holds for the brightness column parsed by the same code | **no evidence; cannot be excluded without the raw CSV for that window** |
| 6 | Duplicate or repeated observations | none | F7: no repeated coordinates, UNIQUE key | **excluded for exact repeats** (near-repeats from overlapping scans: not shown) |
| 7 | Partial response / unexpected field values | none | the run stored 23,716 rows, 0 rejected, status ok (F10); all confidence letters were valid | **no evidence** |
| 8 | Different retrieval window | all products were requested with the same day range in the same run | the window is identical for the three sensors and the anomaly is two minutes wide | **does not explain it** |
| 9 | An unusual or erroneous *input* from the provider (processing, calibration, a glint/solar-reflection effect on water in two granules) | transient, single sensor, daytime, I4-saturated, compact, over sea, low FRP, no corroboration | no raw data, no view geometry, no land/water mask applied, cause not identified | **HYPOTHESIS, the most consistent with F2-F9, unproven** |

## 6. Evidence that would separate real variation from parsing errors

1. **The raw CSV for that window** (NASA FIRMS archive request for `VIIRS_NOAA20_NRT`, area `95,-11.5,141.5,6.5`, date 2026-10-25): compare the raw `confidence`, `bright_ti4`, `scan`, `track`, `version` of the 04:27 and 04:29 rows with what the database holds. A match proves the pipeline stored what NASA sent and moves the question to the provider/algorithm; a mismatch is a parser defect.
2. **Pixel footprint** (`scan`, `track`): glint-type or edge-of-swath artefacts differ from interior pixels.
3. **A land/water mask** applied to the 10,936 rows (this is a geometric test, no satellite data needed).
4. **Independent observations of the same area and time:** FIRMS MODIS or other VIIRS products, geostationary imagery (Himawari), or NASA's own FIRMS map for that day. Real fires persist and are seen by neighbouring passes; sensor artefacts do not.
5. **View and sun geometry** (satellite position from orbit elements for 04:27-04:29Z) to evaluate a reflection explanation.
6. **Whether FIRMS later reprocessed those rows** (standard-processing product, or a later NRT pull): an artefact may disappear, a real fire stays.
7. **The same breakdown on other days and months** (`diagnose_source_quality`, per-minute counts and the `rows at the maximum I4` block) to learn how often such minutes occur.

## 7. Limits of this audit

* The raw CSV, the API, the day-range and time of the quoted check, and the user's current database are not available here. Everything marked DB-SNAPSHOT describes a file state of 2026-10-30.
* The snapshot's province attribution used the boundary file present in that snapshot (provenance not independently verified), so "outside every province" is not "over water".
* No claim is made that the 25 Oct NOAA-20 rows are false detections. They are **unexplained, unverified and concentrated**.

## 8. Recommended next actions (nothing below was implemented)

1. **Do not delete or alter the rows.** Keep the raw observations.
2. **Do not exclude them from KPIs yet.** First measure the impact (KPIs and rankings with and without the two minutes) and validate any classification rule on more than one event.
3. **Add storage for the missing evidence** (`scan`, `track`, `version`) through an additive migration, so the next anomaly can be diagnosed without a re-download. Requires a decision because it changes the schema; none was made here.
4. **Design quality flagging (P-next)** along these lines: a separate table (flag, reason, evidence, created-at, created-by, revoked-at), never a column that overwrites data; a *burst indicator* (minute count far above the source's own median, as in the diagnostic) combined with a *corroboration check* (other sensors' detections in the same area within a short window) and, if available, a land/water mask; labels such as `suspected_anomaly`, reviewable and revocable; **raw KPIs and quality-screened KPIs shown side by side**, never silently replaced.
5. **Surface the confidence caveat to users:** the "high-confidence detections" KPI is a count of rows the algorithm marked high, and in the stored data that coincides with I4-ceiling pixels (F5); say so in About & Methodology.
6. **Obtain the raw CSV for 2026-10-25** (evidence item 1) when a live FIRMS request is acceptable; it decides between "provider/algorithm output" and "pipeline defect".
7. **Run `diagnose_source_quality`** on the real database at intervals (weekly) to see whether other burst minutes exist. It is safe while the application runs (default `--mode auto`; see section 9) and `--save-snapshot` keeps a consistent copy of each run.

## 9. Reproducing the database-derived numbers (later, when you choose to)

```powershell
cd backend
python -m scripts.diagnose_source_quality data\fire.db --source VIIRS_NOAA20_NRT --since 2026-10-25 --until 2026-10-26
python -m scripts.diagnose_source_quality data\fire.db --save-snapshot $HOME\fire-snapshot-20261101.db      # optional: a consistent, self-contained copy for later study
```
Do **not** copy `fire.db` by hand: the application writes in SQLite WAL mode, so committed rows can still be in `fire.db-wal`, and a hand copy (or an immutable read) would silently leave them out. The tool looks at the side files, uses the online backup API when WAL content exists (`--mode auto`, default), refuses `--mode immutable` when that would hide committed rows, never modifies the original's main file or `-wal`, never imports the application, reads `.env` or environment variables, and labels every result "database-derived". See its docstring, `tests/test_diagnose_source_quality.py` and `tests/test_diagnose_wal.py`.

*Note on the DB-SNAPSHOT used in this audit:* it came from a `fire.db` file inside an uploaded ZIP. The ZIP did not include a `-wal` file, so any transaction that had been committed to the WAL but not yet checkpointed at the moment the ZIP was made is **not** in that snapshot. Treat the counts above as "what the file contained", not as proof of what the live database held at that time.
