# Sunward · European Climate Explorer specification

| Field | Value |
| --- | --- |
| Specification ID | SUNWARD-SPEC-001 |
| Revision | 3 · 2026-12-15 |
| Status | Pilot behavior accepted by the user on 2026-12-15. Live CLI diagnostic, import and offline comparison verified on 2026-12-16. |
| Basis | Original European Climate Explorer brief (`34e90bc`) and the user's request to deploy Compose and connect using `OPEN_METEO_BASE_URL`. |

## Objective and scope

The ERA5 pilot tests whether someone planning a winter stay can compare
sunny, dry and mild days against Sanremo. Import Nice, Sanremo and Genoa
for January 1 through December 31, 2025 inclusive. Compare December on
macOS, then change dates or thresholds offline.

This pilot validates the workflow and data contract. Defer climate
conclusions, Europe-wide grid scans and town matching, the 2006–2025
analysis, comparable five- and ten-year windows, Prague as a reference,
gloomy streaks, year-to-year reliability, SARAH-3, station checks and an
interactive map. See [pilot closeout](#pilot-closeout-evidence) for local
checks and the [follow-on proposal](european-climate-explorer-follow-on.md)
for later IFS work and historical comparisons.

Keep Compose configuration and the Python CLI in the repository. The
operator provisions Ubuntu, deploys and syncs the archive. The CLI stores
and analyses data on macOS. The original brief proposed direct private
access or an SSH tunnel and preferred Python 3.13, uv, httpx, pytest and Ruff.

## Requirements

### Serve and retrieve

- **R1 — Deployment.** Supply Open-Meteo Docker Compose for Ubuntu and
  document archive mounts. The operator deploys it for access from the Mac.
- **R2 — Endpoint URL.** Supply an example environment file and document
  how to set `OPEN_METEO_BASE_URL` to the deployed service's base URL.
  Require it for diagnostics and import. Cached comparison and export
  must work with it unset.
- **R3 — Shortlist and archive contract.** Accept a CSV with `location_id`,
  `name`, `latitude` and `longitude` plus inclusive CLI start and end dates.
  Keep each place's ID and requested coordinates stable across imports and
  comparisons in a dataset. Before retrieval reject blank IDs or names,
  duplicate IDs, non-finite coordinates, latitude outside ±90°, longitude
  outside ±180° and invalid or reversed dates. Query only the configured
  `/v1/archive` with `models=era5`, `timezone=UTC` and `elevation=nan`.
  Request all six daily variables in the units below.
- **R4 — Sanremo diagnostic.** Before import, use a small Sanremo request
  to distinguish an unreachable endpoint, a response with gaps and a
  complete usable response. Report reachability, HTTP or contract failures
  and available coordinates, dates, units and field coverage.

| Daily variable | Canonical unit |
| --- | --- |
| `sunshine_duration` | Seconds |
| `daylight_duration` | Seconds |
| `temperature_2m_mean` | °C |
| `temperature_2m_min` | °C |
| `temperature_2m_max` | °C |
| `precipitation_sum` | mm |

### Store

- **R5 — Local cache and provenance.** Separate retrieval, storage and
  analysis. Store validated UTC daily rows in local Parquet by dataset,
  location ID and returned date. Keep source, model, requested and returned
  coordinates, units and UTC day basis. Preserve nulls on usable rows.
  Report missing dates. Validate source units against the table. Flag and
  exclude observations with unverifiable dates or units from comparison.
  Retain other valid observations.
- **R6 — Recoverable imports.** Bound retries. Keep saved data queryable
  after partial failure or interruption. Equivalent reruns must yield one
  row per key and identical analytical results. Report gaps, elapsed time,
  rows and disk usage.
- **R7 — Repository hygiene.** Exclude downloaded archives, local caches
  and secrets from Git.

### Compare

- **R8 — Offline periods and output.** Use DuckDB for cached UTC calendar
  years, months or custom inclusive ranges. Show the same comparison in
  a readable table and optional CSV. Identify the period, thresholds and
  ranking metric. Include the shortlist and mark Sanremo as reference
  when present.
- **R9 — Metric values.** Report total sunshine hours, average daily means,
  highs and lows, and each of the six day counts below. Apply supported
  threshold overrides to cached data and show the values used.
- **R10 — Missing data and coverage.** Show valid and expected days per
  metric and location. Expect every UTC date in the period. Count a day
  only when all required inputs are usable. Mark subsets partial and zero
  valid days unavailable. Distinguish missing inputs from measured zeros.
  Flag missing inputs and zero daylight separately. Sunshine fractions
  require positive daylight and usable sunshine duration. With usable
  sunshine, zero-daylight days still contribute to sunshine hours and
  gloomy-day counts.
- **R11 — Rankings.** Rank descending by sunny days, total sunshine hours
  or pleasant winter days. By default, withhold rank for incomplete coverage
  of the selected metric. Keep values, coverage and exclusion reason visible.
- **R12 — Model and shared grid cells.** Label sunshine as an ERA5 model
  estimate. Flag locations sharing a returned ERA5 grid coordinate in the
  dataset. Retain each identity and comparison row.

### Metric definitions

Divide sunshine duration by daylight duration for the sunshine fraction.
Apply thresholds before rounding. Count days independently. At defaults,
sunny days also count as mostly sunny. Divide total valid sunshine seconds
by 3,600 for hours. Average each temperature field over its own valid dates.

| Day count | Default condition |
| --- | --- |
| Sunny | Sunshine fraction ≥ 70% |
| Mostly sunny | Sunshine fraction ≥ 50% |
| Gloomy | Sunshine duration < 3,600 seconds |
| Wet | Precipitation ≥ 1 mm |
| Pleasant winter | Sunshine fraction ≥ 50%, precipitation < 1 mm and daily maximum ≥ 15 °C |
| Pleasant general | Sunshine fraction ≥ 50%, precipitation < 1 mm and daily maximum from 18 °C through 27 °C inclusive |

### Verify and document

- **R13 — Reproducible workflow.** Provide copyable README commands for Compose
  validation, local setup, Sanremo diagnostics, the full 2025 pilot import,
  the December 2025 offline ranking, CSV export and tests. Include the Nice,
  Sanremo and Genoa shortlist as a reproducible pilot input.
- **R14 — Fixture and live evidence.** Verify software behavior with clearly
  marked synthetic fixtures that cover exact rankings, equivalent reruns,
  interruption recovery, offline threshold changes, equality, nulls, zero
  daylight, conversion from sunshine seconds to hours, shared grid cells, leap
  days and dates across New Year. Use the Sanremo diagnostic to establish live
  archive coverage before attempting the full pilot.

## Acceptance checks

- **AC1 (R1).** Validate Compose. Check the documentation identifies
  which host directories to populate and where Compose mounts them.
- **AC2 (R2, R3).** Import a valid CSV and date range against a controlled
  endpoint. Check host, archive path, exact settings, inclusive dates,
  requested coordinates and all six variables. Blank names or IDs,
  invalid coordinates, duplicate IDs and reversed or invalid dates must
  fail before any request. With the endpoint unset, expect a missing-setting
  error for network commands and a successful cached comparison.
- **AC3 (R4, R5).** Verify Sanremo diagnostics distinguish an unreachable
  service, HTTP failure, missing dates or fields, unexpected units and
  complete responses. Check available contract details. Exclude values
  with unvalidated units while keeping other valid observations usable.
- **AC4 (R5, R6).** Interrupt a fixture import after a write. Query saved
  Parquet rows and check provenance. Resume, then repeat. Expect unique
  keys and the same results as an uninterrupted import. Force persistent
  failure. Verify retries stop and the summary shows gaps, elapsed time,
  rows and disk usage.
- **AC5 (R7).** Check ignore rules and tracked files for downloaded archives,
  cached Parquet and local credentials. Git must ignore generated files
  and track the credential-free example environment file.
- **AC6 (R8, R9).** Block endpoint access and unset `OPEN_METEO_BASE_URL`.
  Include February 29, 2024. Expect 366 days for 2024, 29 for February
  2024 and two for December 31 through January 1 inclusive. Check table
  and CSV agree on shortlisted locations, values, coverage and rank.
  Verify settings and the reference marker when Sanremo is present.
- **AC7 (R9, R10, R14).** Test synthetic values at and on both sides of
  50% and 70% sunshine, 3,600 seconds, 1 mm and 15, 18 and 27 °C. Check
  every count and temperature average, including overlapping sunny and
  mostly sunny days. Expect 1.5 hours for 5,400 valid sunshine seconds.
  Include missing dates, null fields and zero daylight with measured zero
  sunshine. Check coverage, partial and unavailable results and distinct
  flags. The zero-daylight row contributes to sunshine hours and adds one
  gloomy day but cannot support fractions. Change a threshold offline and
  verify the affected counts change without reimport.

- **AC8 (R10, R11, R14).** For a two-day period with 10 hours of daylight daily,
  use synthetic locations A, B and C. Give A 7 and 7 sunshine hours, B 10 and
  5, and C 9 and 6. Give all days 0 mm precipitation and daily maxima of
  14 °C for A, 16 °C for B and 17 °C for C. Verify sunny-day counts of
  A=2, B=1 and C=1, sunshine totals of A=14, B=15 and C=15 hours, and
  pleasant winter-day counts of A=0, B=2 and C=2. Check descending rank for
  each metric, including equal scores. Set C's precipitation to null on one
  day and verify C remains rankable for both sunshine metrics and is excluded
  from the pleasant winter ranking with coverage of 1/2.
- **AC9 (R12).** Import two requested locations whose responses contain the
  same returned coordinates. Verify both rows retain their names and requested
  coordinates, show the shared-cell flag and identify sunshine as an ERA5
  estimate.
- **AC10 (R13, R14).** Follow the README from a fresh checkout through Compose
  validation and macOS setup. Using marked synthetic data, run the tests and
  the offline report and export commands. Once the operator's archive is
  available, use the same documented workflow for the live Sanremo diagnostic,
  the full pilot import and the cached December 2025 comparison.

## Live archive verification

On 2026-12-16, the operator accepted the ERA5 deployment based on live
endpoint checks. Both Sanremo requests to `https://meteo.tuks.cz/v1/archive`
returned HTTP 200 and the grid cell `43.75,7.75`. All six fields matched
their expected units and had complete coverage for January 1 and December
29–31, 2025.

The full 2025 import wrote 1,095 unique daily rows across Nice, Sanremo and
Genoa, with complete coverage for every field. An equivalent import left the
three Parquet files byte-for-byte identical. The offline December report and
CSV export had complete coverage for all 31 days. Nice and Sanremo each had
22 sunny days and Genoa had 13. [Pilot replay workflow](../../README.md#run-the-2025-pilot)

The [Open-Meteo Historical Weather API documentation](https://open-meteo.com/en/docs/historical-weather-api)
describes the daily variables and response format. The Sanremo diagnostic
verifies what the configured deployment actually returns.

## Pilot closeout evidence

On 2026-12-16, a fresh local checkout passed the
bootstrap Compose config check with v5.8.1 and the documented example
environment. A fresh Python 3.13 environment synced from the lock file
using the local uv package cache. The installed CLI help and version,
README synthetic import, offline comparison and export passed.

| Pilot check | Observed evidence |
| --- | --- |
| AC1 | Compose profile rendered with the documented existing serving and writable staging bind mounts. |
| AC2 | CLI tests checked the import host, path, exact query and invalid input handling. Import requires the endpoint, and the synthetic offline comparison passed with the endpoint unset. |
| AC3 | Diagnostic fixtures distinguished transport, HTTP, response, unit and coverage failures. Invalid units left the affected comparison input unavailable unless a validated observation was already cached. |
| AC4 | Cache tests checked retry and interruption behavior, exact persisted provenance, non-destructive refresh over nulls, conflict rejection, and comparison and export equality after recovery and an equivalent rerun. |
| AC5 | Git ignored sample `.om`, Parquet and dotenv paths. The two credential-free examples and version pin were tracked. There were no tracked `.om` or Parquet files. |
| AC6 | Offline tests checked 366-, 29- and two-day intervals, the shortlist boundary, reference and output parity with the endpoint unset. |
| AC7 | Boundary tests isolated every threshold and zero-daylight behavior, asserted every count and temperature average, and verified partial and unavailable results and an offline threshold override. |
| AC8 | The complete A/B/C results and the incomplete C fixture matched the expected rankings under all three choices. |
| AC9 | The report and CSV preserved both identities and requested coordinates for a shared cell and showed ERA5 estimate attribution. |
| AC10 | The clean-checkout workflow passed locally. Replaying the Mac cache offline reproduced the December scores of 22, 22 and 13 sunny days and complete coverage in the report and export. See [live archive verification](#live-archive-verification) for the diagnostic, import and acceptance evidence. |

Ruff format and lint, ty, five import contracts, 73 tests at 100% measured
branch coverage and `git diff --check` passed. The focused archive CLI and
failure suite passed all 69 cases.
