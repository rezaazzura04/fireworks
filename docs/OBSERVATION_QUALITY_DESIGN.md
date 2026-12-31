# Observation quality architecture (design, not implemented)

Written 2026-10-31. **Design only: no migration was created, the existing schema was not changed, no observation was flagged, excluded or altered, and no KPI changed.** Worked example: the NOAA-20 anomaly of 2026-10-25 (`docs/NOAA20_SOURCE_QUALITY_AUDIT.md`). Numbers marked DB-SNAPSHOT come from the `fire.db` file inside the earlier-uploaded `FireWorks.zip` (state of 2026-10-30, no `-wal`), not from the live database.

## 1. What this must achieve (requirements)

1. **Preserve every original observation** and every NASA-provided field. `confidence` is NASA's and is never overwritten, re-derived or "corrected".
2. **Never delete** a suspicious detection, and never drop one from a statistic automatically.
3. **Store three additional raw fields**, `scan`, `track`, `version`, that the CSV carries and the application currently discards.
4. **A separate quality-assessment layer** where an observation can carry **several flags**, each with its rule and rule version, evidence, time and author.
5. **Revocation and review history:** a flag can be revoked or confirmed; nothing is edited in place; the full history is kept.
6. **Automated vs human-reviewed** is explicit on every flag.
7. **Raw KPIs and quality-screened KPIs are separate products**, shown together, never silently swapped; screening is an explicit, named, versioned profile.
8. **Additive and backward-compatible:** existing queries, API fields, the dedup key and the scheduler behave as before.

## 2. Part A: storing `scan`, `track`, `version`

**Why:** they are the evidence that was missing in the NOAA-20 audit: `scan`/`track` give the pixel footprint (it grows toward the swath edge, so artefacts at the edge differ from nadir pixels), `version` gives the processing version (a re-processed row can differ).

**Design:** a **1:1 side table**, not three new columns on `observations`:

```
observation_raw_extra(
  observation_id INTEGER PRIMARY KEY REFERENCES observations(id),
  scan_km REAL NULL, track_km REAL NULL, product_version TEXT NULL,
  extra_parse_status TEXT NOT NULL            -- 'ok' | 'absent' | 'unparsable'
)
```

* Why a side table: `observations` stays narrow (it is scanned by every KPI query; the covering indexes from migration 004/005 would not change), the new data is optional, and it can be populated for new rows now and for old rows only if a deliberate re-fetch is ever approved. Existing rows simply have no side row, which means "never captured", **not** "zero".
* **Parser:** `scan`, `track`, `version` become *optional* known columns (the required set is unchanged, so an old-format CSV still parses). A value that cannot be read becomes `NULL` with `extra_parse_status='unparsable'` and a counter in the ingestion diagnostics; **an unreadable extra field never rejects a row** (the observation is more valuable than its extras).
* **Same transaction** as the observation insert (`INSERT OR IGNORE` for the observation; insert the side row only for newly inserted observations, found by the unique key). Duplicates (already stored rows) do not get their extras rewritten.
* **First-wins stays**: `INSERT OR IGNORE` already keeps the first stored row of a key. Whether FIRMS revises NRT rows later is **not tested**; if it is shown to happen, revisions go to an append-only `observation_revisions(observation_id, seen_at, fields_json)` table; they never replace the stored row.
* **Defence in depth (to be decided):** a trigger that aborts any `UPDATE` of the NASA-provided columns of `observations` (`confidence`, `frp_mw`, `bright_ti4`, `bright_ti5`, `acq_datetime_utc`, `latitude`, `longitude`, `source`, `satellite`) would make "never overwrite NASA confidence" a database guarantee and not only a convention. It must be evaluated for interaction with `province` / `province_ver` updates (excluded from the trigger) and with future repair tooling.

## 3. Part B: the quality-assessment layer (separate tables)

```
quality_rule(
  rule_id TEXT, rule_version INTEGER, kind TEXT,           -- 'row' | 'group'
  description TEXT, parameters_json TEXT, status TEXT,     -- 'draft' | 'active' | 'retired'
  created_at TEXT, created_by TEXT,
  PRIMARY KEY (rule_id, rule_version))

quality_assessment(                                        -- one row per (target, flag, rule version, run)
  assessment_id INTEGER PRIMARY KEY,
  scope TEXT NOT NULL,                                     -- 'observation' | 'group'
  observation_id INTEGER NULL REFERENCES observations(id), -- scope = 'observation'
  group_key TEXT NULL,                                     -- scope = 'group', e.g. 'VIIRS_NOAA20_NRT|2026-10-25T04:27'
  flag TEXT NOT NULL,                                      -- vocabulary below
  rule_id TEXT NOT NULL, rule_version INTEGER NOT NULL,
  origin TEXT NOT NULL,                                    -- 'automated' | 'human'
  status TEXT NOT NULL,                                    -- current state, see section 4
  evidence_json TEXT NOT NULL,                             -- counts, thresholds, distances, layer-set version ...
  run_id TEXT NOT NULL, created_at TEXT NOT NULL,
  FOREIGN KEY (rule_id, rule_version) REFERENCES quality_rule)

quality_assessment_event(                                  -- append-only history, never updated or deleted
  event_id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES quality_assessment,
  event_type TEXT NOT NULL,                                -- 'created' | 'reviewed_confirmed' | 'reviewed_rejected' | 'revoked' | 'reinstated' | 'superseded'
  actor TEXT NOT NULL, actor_kind TEXT NOT NULL,           -- 'rule' | 'human'
  reason TEXT NOT NULL, evidence_json TEXT NULL, at TEXT NOT NULL)

screen_profile(
  profile_id TEXT, profile_version INTEGER, flags_json TEXT, -- which (flag, status) combinations are excluded in the screened view
  status TEXT,                                               -- 'draft' | 'validated' | 'retired'
  validated_by TEXT NULL, validated_at TEXT NULL, notes TEXT,
  PRIMARY KEY (profile_id, profile_version))
```

* **Several flags per observation:** each flag is its own assessment row; rows and groups can carry many.
* **Group scope** avoids writing 10,936 identical assessments for one anomaly: a group assessment applies to every observation whose `source` and acquisition minute match the `group_key`. A view `observation_quality_v` expands row and group assessments per observation for queries.
* **Rule versions:** a rule's parameters and logic are frozen per `(rule_id, rule_version)`. Changing a threshold creates a new version; a new run writes new assessments and marks the earlier ones `superseded` through events. Nothing is edited.
* **Evidence** is stored with the assessment (the values the rule saw), so a flag can be audited without re-running anything.
* **Flag vocabulary (initial, extensible):** `burst_minute` (count), `i4_ceiling_dominated` (brightness), `uncorroborated` (other sensors), `over_water_reference` (territory layer), `edge_of_swath` (needs `scan`), `rejected_values_in_response` (ingest), `suspected_anomaly` (a *composite* of the others). A flag says "this property was observed", **not** "this detection is false".
* **Writer:** an offline, idempotent job (`assess_quality`) that **reads** `observations` and **writes only** the quality tables (unique on target, flag, rule version, run); it never writes to `observations`. Humans write through a review command that appends events.

## 4. Lifecycle, revocation and review

States of `quality_assessment.status` (derived from the last event, and stored for cheap reads in the same transaction as the event):

`proposed` (automated, unreviewed) -> `confirmed` (human agrees) | `rejected` (human says the flag is wrong: the observation is fine) | `revoked` (withdrawn: rule retired, evidence changed) -> `reinstated` | `superseded` (a newer rule version re-assessed it).

* Every transition is an **event** with actor, kind (rule or human), reason and time. **Automated flags are never shown as human-reviewed**; the UI/API expose `origin` and the review state.
* A human can overturn an automated flag (`rejected`) or a human flag (`revoked`); both stay in history.
* A retired rule revokes its open assessments by event, not by deletion.

## 5. Raw KPIs vs quality-screened KPIs

* **Raw KPIs** are today's queries, unchanged. They remain the default and the contract of every existing endpoint.
* **Screened KPIs** apply a **named, versioned screen profile**: observations carrying an active flag in the profile's set are excluded from that second number. The default profile is **empty**, so screened = raw until a profile has been validated.
* **The API returns both** (`raw`, `screened`, `excluded_count`, `profile`), the UI shows both side by side with the exclusion count and a link to the review list; a CSV export includes the flag columns and filters nothing unless asked.
* **A profile may be promoted only after validation** on more than one event (section 7), by a named person, with the evidence recorded.
* Nothing in the screened path changes classifications or confidence: it is a *filter in a view*.

## 6. Worked example: NOAA-20, 2026-10-25 (DB-SNAPSHOT; nothing below was applied to any data)

**Facts the rules would see:** minutes 04:27Z (8,111 rows) and 04:29Z (2,825) of `VIIRS_NOAA20_NRT`: 10,936 rows; I4 at its ceiling in 89.5% and 75.4% of them (vs 2.4% for the rest of NOAA-20); all daytime; mean FRP 5.7 and 5.9 MW; 2.0% and 21.0% attributed to a province; 9,975 in lat -11.5..-5.15, lon 133.0..134.94; 1 SNPP and 0 NOAA-21 detections in that box on that day; 91.7% of the rows on no Natural Earth land polygon.

**Rules (all `draft`, automated, versioned):**

| Rule | Fires when | Evidence stored | On this event |
|---|---|---|---|
| `burst_minute_v1` (group) | rows in a source-minute > max(200, 10 x the source's median rows per minute) | rows, median, threshold | **04:27 (8,111) and 04:29 (2,825)**: both fire |
| `i4_ceiling_dominated_v1` (group) | share of rows at the maximum `bright_ti4` of the selection > a margin over the source's own baseline | share, baseline, ceiling value | 89.5% and 75.4% vs 2.4% baseline: fires |
| `uncorroborated_v1` (group) | other sensors have < k detections within the group's 1-degree cells and +-90 min | counts, window, cells | 1 SNPP, 0 NOAA-21: fires |
| `over_water_reference_v1` (row, needs the territory layer) | the point is on no land of the land reference | layer-set version, distance to nearest land | 91.7% of rows: fires on those |
| `edge_of_swath_v1` (row, needs `scan`) | `scan` above the source's swath-edge threshold | scan, threshold | **cannot run**: `scan` was never stored for these rows (this is why Part A exists) |

**Composite `suspected_anomaly_v1`** = `burst_minute` AND (`i4_ceiling_dominated` OR `over_water_reference`) AND `uncorroborated`. Its status: `proposed`, **origin automated, not reviewed**, `draft` in no screen profile.

**Why a single count rule is not enough (DB-SNAPSHOT):** `burst_minute_v1` alone would also flag **four other minutes**: NOAA-21 2026-10-24T18:15Z (1,560 rows), NOAA-21 2026-10-29T05:40Z (985), NOAA-21 2026-10-30T05:23Z (833) and SNPP 2026-10-24T06:12Z (1,050). Their I4-ceiling shares are 1.1%, 1.6%, 5.5% and 4.1%, and 98-100% of their rows are attributed to provinces: they look like busy passes over fire areas, **not** like the NOAA-20 minutes. That is exactly why flags are *evidence for review*, why the composite requires several independent signals, and why no profile may be promoted on one event. (It is also why the thresholds must be calibrated on a longer history than the five days in the snapshot: a median over five days is unstable.)

**Review path:** a reviewer opens the group, sees the evidence and (when available) the raw FIRMS CSV for that day (P2 audit, evidence item 1), and either confirms (`reviewed_confirmed`), rejects (`reviewed_rejected`: it was real) or leaves it `proposed`. Every action is an event.

**What the dashboard would show if (and only if) a validated profile excluded `suspected_anomaly`:**

| | Raw | Screened | Excluded |
|---|---|---|---|
| NOAA-20 detections, 25 Oct | 11,333 | 397 | 10,936 |
| NOAA-20 high-confidence, 25 Oct | 9,399 | 9 | 9,390 |
| All detections in the snapshot | 35,390 | 24,454 | 10,936 |
| All high-confidence in the snapshot | 10,017 | 627 | 9,390 |
| Total FRP, snapshot (MW) | 250,272.6 | 187,418.1 | 62,854.5 |
| Province attribution share | 65.6% | 92.0% | |

These are **illustrations of impact**, not a decision: today the default profile is empty and every KPI equals the raw value. Note how much of the "unattributed" problem (section 1 of the territorial design) is this one event: the screened attribution share is 92.0% in the snapshot.

**What is explicitly *not* done:** no confidence change; no deletion; no automatic exclusion; no wording such as "false detection"; no claim about the cause (hypotheses stay in the audit document).

## 7. Validation before any rule or profile is used

1. **Labelled events:** at least the NOAA-20 event plus ordinary busy passes (the four above) and, when obtained, confirmed anomalies from NASA or from the user's own notes. Measure, per rule and composite, how many ordinary busy passes it would flag (false-positive rate) and how many known anomalies it catches.
2. **Stability:** rule behaviour must not depend on the length of history; the baseline window is a rule parameter, validated on at least several weeks.
3. **Impact analysis:** KPIs, rankings and charts with and without the profile, on real months, published in the review UI.
4. **Review sign-off** recorded in `screen_profile.validated_by/at`.
5. **Stop conditions:** a profile that would exclude detections in a province/day that no reviewer has inspected; a rule that fires on more than a configured share of passes; a threshold being tuned on the same event it is judged on.

## 8. Migration and implementation plan (for a later, approved step)

* Migrations 006+ create the new tables, indexes and the view; **no existing table, column, index or constraint is altered**; nothing is back-filled.
* Parser/ingest change limited to the optional extras and their counters; scheduler untouched.
* `assess_quality` is read-only on `observations`; the review command appends events.
* API: additive `quality` blocks; every existing field keeps its meaning; UI work (a review list, the raw/screened pair) is a separate approved step.
* **Tests:** every guarantee in section 1 as a test (a quality write path cannot update `observations`; confidence unchanged after any quality operation; revocation preserves history; duplicate runs are idempotent; raw KPIs identical with and without quality rows; empty default profile gives screened == raw), plus mutation checks on the guards.
* **Risks:** noisy flags eroding trust (hence evidence, review and the empty default profile); rule drift (hence versioned rules); a screened KPI mistaken for the truth (hence both numbers always shown); storage growth (group scope, JSON evidence kept small).

## 9. Open decisions

1. Whether to add the defensive trigger on NASA-provided columns.
2. Who reviews and where the reviewer identity comes from in a single-user local application.
3. Whether revisions of NRT rows (if FIRMS issues them) are worth capturing.
4. Whether a one-off re-fetch to fill `scan`/`track`/`version` for existing days is wanted (it needs a live FIRMS request and is not part of this design).
