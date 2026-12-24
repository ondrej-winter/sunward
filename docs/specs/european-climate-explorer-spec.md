# Sunward · European Climate Explorer specification

| Field | Value |
| --- | --- |
| Specification ID | SUNWARD-SPEC-001 |
| Revision | 3 · 2026-12-15 |
| Status | Pilot behavior accepted by the user on 2026-12-15. Live CLI diagnostic, import and offline comparison verified on 2026-12-16. |
| Basis | [European Climate Explorer brief](../ideas/european-climate-explorer.md) and the user's follow-up to deploy Compose and connect using `OPEN_METEO_BASE_URL`. |

## Objective and scope

A person considering a winter stay can compare a shortlist of European places with
Sanremo by counting sunny, dry and mild days. After importing the data, they can
change the dates and thresholds and repeat the comparison offline on macOS.

The pilot covers Nice, Sanremo and Genoa from January 1 through December 31,
2025, inclusive. The December 2025 comparison exercises the cached pilot. The
pilot validates the workflow and data contract. Climate conclusions, Europe-wide
grid scanning and town matching, the 2006–2025 analysis, and comparable five-
and ten-year windows are follow-on work. Prague as a reference, gloomy streaks,
year-to-year reliability, SARAH-3, station checks and an interactive map are also
outside the pilot scope.

See the [pilot closeout](#pilot-closeout-evidence) for the local checks and
the [follow-on proposal](european-climate-explorer-follow-on.md) for the
subsequent IFS workflow and historical comparisons.

The repository will contain the Compose configuration and Python CLI. The
operator handles Ubuntu provisioning, deployment and archive synchronization.
The CLI stores data and performs all analysis on macOS. Python 3.13, uv, httpx,
pytest and Ruff are preferred tooling from the brief.

## Requirements

### Serve and retrieve

- **R1 — Deployment.** Supply a Docker Compose configuration for Open-Meteo on
  Ubuntu and document the required archive data mounts. The operator deploys
  the service and makes it reachable from the Mac.
- **R2 — Endpoint URL.** Supply an example environment file with
  `OPEN_METEO_BASE_URL` and document setting it to the deployed service's base
  URL. Require it for diagnostics and import. Cached comparison and export
  work with the variable unset.
- **R3 — Shortlist and archive contract.** Accept a CSV with columns
  `location_id`, `name`, `latitude` and `longitude`, plus an inclusive start and
  end date supplied to the CLI. Use the same `location_id` and requested
  coordinates for a place across imports and comparisons in a dataset.
  Reject blank IDs or names, duplicate IDs, coordinates outside
  latitude ±90° or longitude ±180°, non-finite coordinates, and invalid or
  reversed dates before retrieval. Query only the configured
  `/v1/archive` endpoint with
  `models=era5`, `timezone=UTC` and `elevation=nan`. Request all six daily
  variables in the units below.
- **R4 — Sanremo diagnostic.** Provide a small Sanremo request that reports
  connectivity and checks the archive contract before the pilot import. Report
  endpoint reachability, any HTTP or archive contract failure, and returned
  coordinates, dates, units and field coverage when available. Distinguish an
  unreachable endpoint from a successful response with gaps and from a complete,
  usable response.

| Daily variable | Canonical unit |
| --- | --- |
| `sunshine_duration` | Seconds |
| `daylight_duration` | Seconds |
| `temperature_2m_mean` | °C |
| `temperature_2m_min` | °C |
| `temperature_2m_max` | °C |
| `precipitation_sum` | mm |

### Store

- **R5 — Local cache and provenance.** Keep retrieval, storage and analysis
  separate. Store validated UTC daily rows in local Parquet keyed by dataset,
  location ID and date. Preserve the source, model, requested and returned
  coordinates, units and UTC day basis. Associate each usable observation with
  its returned date. Preserve nulls for missing observations on usable rows
  and report missing dates. Validate source units against the table above.
  Flag observations whose units or dates cannot be validated and treat them as
  unavailable for comparisons. Preserve other observations that pass validation.
- **R6 — Recoverable imports.** Bound retries. After partial failure or
  interruption, keep successfully persisted data queryable. An equivalent rerun
  produces one row per key and the same analytical results. Report gaps,
  elapsed time, rows and disk usage.
- **R7 — Repository hygiene.** Keep downloaded archive data, local caches and
  secrets out of Git.

### Compare

- **R8 — Offline periods and output.** Use DuckDB to compare cached data for a
  UTC calendar year, a UTC calendar month or a custom inclusive UTC date range.
  Show a readable table and offer CSV export of the same comparison. Identify
  the selected period, thresholds and ranking metric in the comparison. Include
  the locations in the shortlist and mark Sanremo as the reference when included.
- **R9 — Metric values.** Report total sunshine hours, average daily mean
  temperature, average daily high and average daily low. Show the six day
  counts in the table below individually. Apply supported threshold overrides
  to the existing cache and make the applied values visible in the output.
- **R10 — Missing data and coverage.** Show valid and expected days per metric
  and location. Expected days include every UTC date in the selected period.
  A day is valid for a metric when all its required inputs are usable. Keep
  missing input distinct from a measured zero. Compute the sunshine fraction
  only when daylight is positive and sunshine duration is usable. A day with
  zero daylight can still contribute to total sunshine hours and the gloomy
  count if its sunshine duration is usable. Flag zero daylight and missing
  inputs separately. Mark results based on a subset of days as partial and show
  an unavailable value when a metric has zero valid days.
- **R11 — Rankings.** Support ranking by sunny-day count, total sunshine hours
  or pleasant winter-day count, highest value first. By default, exclude a
  location from a ranking when the selected metric has fewer valid days than
  expected. Keep its values, coverage and reason for exclusion visible.
- **R12 — Model and shared grid cells.** Label sunshine as an ERA5 model
  estimate. Flag locations that share a returned ERA5 grid coordinate in the
  same dataset, while retaining both location identities and their comparison
  rows.

### Metric definitions

Sunshine fraction is sunshine duration divided by daylight duration. Evaluate
thresholds on the underlying values before display rounding. Evaluate counts
independently. With the default thresholds, every sunny day also counts as
mostly sunny. Sum valid sunshine seconds and divide by 3,600 for total sunshine
hours. Average each temperature field independently over its valid dates.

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

- **AC1 (R1).** Validate Compose and inspect the documented archive data mounts.
  The configuration validates and the documentation identifies the host
  directories the operator must populate and where Compose mounts them.
- **AC2 (R2, R3).** With a controlled endpoint, import a valid CSV and date
  range. Inspect requests for the configured host, archive path, exact query
  settings, inclusive dates, requested coordinates and all six variables.
  Repeat with a blank name or ID, invalid coordinates, a duplicate ID and
  reversed or invalid dates. Each invalid input fails before any request. With
  the endpoint unset, a network command reports the missing setting and a
  cached comparison succeeds.
- **AC3 (R4, R5).** Exercise the Sanremo diagnostic with an unreachable
  service, an HTTP failure, a response with missing days or fields, a response
  with an unexpected unit and a complete response. Check that the output
  distinguishes these cases and reports available contract details. Check
  that values with unvalidated units are unavailable for comparisons and other
  valid observations from the same response remain usable.
- **AC4 (R5, R6).** Interrupt a fixture import after data have been persisted.
  Inspect the Parquet cache and verify that the persisted rows remain queryable
  and carry the recorded provenance. Resume and repeat the equivalent import.
  Verify that keys are unique and the completed results match an uninterrupted
  import. Exercise a persistent retrieval failure and verify retries stop and
  the summary reports gaps, elapsed time, rows and disk usage.
- **AC5 (R7).** Check Git ignore behavior and tracked files using example
  paths for downloaded archives, cached Parquet and local credentials files.
  The generated files are ignored and the example environment file is tracked
  without credentials.
- **AC6 (R8, R9).** Disable endpoint access, unset `OPEN_METEO_BASE_URL` and
  run annual, monthly and custom comparisons. Include February 29, 2024 in
  the fixture and use December 31 through January 1 as one custom range.
  Verify inclusive dates, expected-day counts of 366 for 2024, 29 for
  February 2024 and two for the cross-year range. Verify the table and CSV
  agree on locations, values, coverage and ranking. Verify that the shortlist
  determines which locations appear, that the comparison identifies its settings
  and that it marks Sanremo as the reference when included.
- **AC7 (R9, R10, R14).** Use synthetic daily rows at the boundaries of 50%
  and 70% sunshine, 3,600 seconds, 1 mm, and 15, 18 and 27 °C. Test equality
  and values on either side. Check every count and temperature average against
  the fixture values, including days that count as both sunny and mostly sunny.
  Verify that 5,400 valid sunshine seconds contribute 1.5 hours. Include missing
  dates, null fields and zero daylight with measured zero sunshine. Verify
  coverage, partial and unavailable values, and distinct flags. Verify that the
  zero-daylight row is valid for total sunshine hours, adds one gloomy day and
  is excluded from fraction-based metrics. Change a threshold offline and verify
  that the relevant counts change without a new import.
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
