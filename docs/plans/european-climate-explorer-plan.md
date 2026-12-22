# European Climate Explorer implementation plan

## Current plan

Use the existing Tuks ECMWF IFS 9 km archive for Europe from January 1,
2017. The baseline comparisons cover 2017–2025 and 2021–2025. The
[follow-on specification](../specs/european-climate-explorer-follow-on.md)
records the comparison method and the completed verification.

1. Reuse cached observations for offline comparisons.
2. When a comparison needs another town, native cell or date range,
   import those inputs from Tuks. Keep the same endpoint, dataset and
   revision when extending an existing cache.
   [On-demand imports](../../README.md#import-and-compare-ecmwf-ifs-from-2017)
3. Run `./refresh.sh` on Ubuntu when the server archive needs newer IFS
   files. Import the requested dates once they are available.
   [IFS deployment runbook](../../open_meteo_deployment/README.md)
4. Use the grid ranking and town shortlist commands for a requested
   discovery area. Exclude towns in France and Spain before selecting
   cells. Keep cross-border cells reached by an eligible town. A
   Europe-wide scan is a separate follow-on.
   [Town shortlist workflow](../../README.md#export-towns-from-ranked-cells)

### December reliability (X2)

The filtered December study covers 77,099 towns in 30,401 IFS cells.
The 2017–2025 cache holds 8,481,879 daily observations. Run the
[offline comparison](../../README.md#compare-year-to-year-reliability-offline)
to compare the two windows using the
[X2 rules](../specs/european-climate-explorer-follow-on.md#year-to-year-reliability).

On 2026-12-22 both windows reproduced the earlier pleasant-day means and
coverage across 60,802 results. An independent pass over the daily rows
confirmed each yearly count and longest gloomy spell. In each window
30,284 cells qualified for a pleasant-day rank. The other 117 had days
with zero daylight. All 30,401 cells had complete sunshine observations
for measuring gloomy spells.

### Discovery traffic estimate

Filtering the dated GeoNames Europe inputs by country code (`FR`, `ES`)
leaves 77,099 towns in 30,401 IFS cells, saving 8,760 cells and 3,942
requests over 2017–2025. The estimates use the two measured Tuks annual
response sizes per cell-day and serial batches of up to 20 cells. They
cover response bodies for an empty cache, before retries, request
overhead, or individual town verification.
[Tuks measurements](../specs/european-climate-explorer-follow-on.md#self-hosted-ifs-discovery)

| Scope | Full calendar years | Grid requests | Response traffic |
| --- | --- | ---: | ---: |
| GeoNames Europe excluding France and Spain | 2017–2025 | 13,689 | ~9.7 GB |
| GeoNames Europe excluding France and Spain | 2021–2025 | 7,605 | ~5.4 GB |
| Italy | 2017–2025 | 1,413 | ~1.0 GB |

For a December ranking, import December 1–31 for each year. This uses
the same number of grid requests. Trimming the two captured Tuks
responses to December and recompressing them locally gives a rough
2017–2025 estimate of 0.4–0.7 GB for the filtered Europe scope and
40–70 MB for Italy.

The archive is available for this workflow. The live checks, fixtures,
and run estimates below are rollout evidence. Use the diagnostics if
there is a coverage or deployment problem.

## IFS rollout evidence

- [x] Verify the hosted IFS selector, first-date coverage, year seam and leap-day response.
- [x] Import IFS-only observations in a model-bound dataset and compute
  daily extrema from the 24 hourly temperatures.
- [x] Import and replay the 2017–2025 shortlist from the hosted IFS
  archive. All three cities had 3,287 unique dates with complete data for
  all six fields. Two offline runs produced identical console and CSV
  output with 780 report rows.
- [x] Provide one on-demand refresh for the 2017-onward regional IFS
  archive. Sync and serve the same directory and check the historical
  files before recreating the service.
- [x] Verify IFS native cell IDs locally against pinned Swift and captured
  IFS responses. Prepare the dated GeoNames candidate lists and verify
  offline grid import, resume, ranking and town export with controlled
  responses. [IFS discovery feasibility](../specs/european-climate-explorer-follow-on.md#discovery-feasibility)
- [x] Measure the effect of geographic scope and distance cutoffs on the
  IFS candidate list. On the dated snapshot, 9 km and 25 km produced
  identical GeoNames Europe lists. Adding Türkiye added 1,260 requests
  over the nine years. Four towns resolved to nearest centres outside
  the archive.
- [x] Measure local resume, ranking and town export at the
  39,161-cell candidate scale. The synthetic ranking covered 128,722,207
  daily rows and produced 10,181,860 export rows. Bounded Parquet scans
  reduced peak memory, and the CLI resumed all nine cached years
  without HTTP requests.
- [x] Measure writes through the normal importer. A 500-cell local
  IFS fixture wrote 182,500 daily rows in 8.90 s, appended a second year
  in 9.79 s and resumed with zero requests or writes. The cache held
  365,000 unique complete cell-days.
  At the full 39,161-cell candidate scale, a cold annual replay wrote
  14,293,765 unique complete cell-days across 1,959 tiles in 712 s.
  An offline rerun skipped every cell in 3.61 s.
  At 500 cells, appending year nine took 10.82 s versus 8.98 s for the
  same year on an empty cache. Existing observations stayed intact.
- [x] Prepare the 20-cell IFS probe for live Ligurian parity and response
  sizing. Exercise its compressed response handling, town matching and
  rejection of inconsistent daily readings locally.
- [x] Bind IFS town datasets to their archive endpoint and recorded
  revision. Verify that disjoint imports from a second endpoint are
  rejected and that town verification checks the grid's source and
  revision. Replaying a legacy hosted IFS cache produced byte-identical
  comparison output after its source was recorded.
- [x] Exercise IFS request recovery with controlled HTTP and connection
  failures. A temporary failure can recover within the run. A tile that
  exhausts its retries is reported and retried on resume alongside any
  incomplete cells.
- [x] Show progress during annual grid imports. The local IFS failure
  and resume fixture verifies cached, complete and retryable cell counts
  on stderr while preserving the final JSON summary on stdout.
  A 2025 replay with the synthetic Europe cache reported 39,161 cached
  cells and zero tiles. Its JSON matched the earlier replay apart from
  elapsed time.
- [x] Prepare the representative European IFS sample from the dated
  GeoNames snapshot. Verify the 20 towns, 19 predicted cells and
  the native-centre export locally, including a reported town mismatch.
- [x] Verify the representative matches against the hosted IFS archive
  for January 1–2, 2017 and then the full year. All 20 towns matched
  their predicted cells, and the annual batch returned all 6,935
  cell-days. Replay produced two identical 2,470-row offline reports.
  The 130 Sanremo metric rows agreed with the hosted shortlist.
- [x] Extend the hosted 19-cell comparison through 2025. All 62,453
  unique cell-days had complete coverage. Both offline exports matched
  across 4,940 rows, the eight and four complete winters, and all 260
  Sanremo values and coverage rows compared with the hosted shortlist.
- [x] Verify the bounded hosted IFS town shortlist for December 2017.
  The rank-1 cutoff kept four tied towns. The rank-6 cutoff kept seven
  towns, including Sanremo and Seborga in one cell. Each passed all
  31 days of individual coverage and the source and cell checks. Both
  offline shortlist and evidence exports replayed byte-for-byte.
  [Shortlist evidence](../specs/european-climate-explorer-follow-on.md#bounded-shortlist-verification)
- [x] Rehearse the archive acceptance commands locally. The first
  diagnostic stopped the incomplete-coverage rehearsal before import.
  Using the stored hosted daily observations and synthetic hourly
  sequences that preserve their extrema, the five date checks passed.
  The documented commands imported 9,861 unique records. The two offline
  exports matched across all 780 rows. The local Tuks Compose render
  confirmed that sync and serving use the same source and that the API
  mount is read-only.
  [Client verification](../../README.md#import-and-compare-ecmwf-ifs-from-2017)

### Live rollout results

On December 17, 2026, Tuks supplied all six fields for the historical
boundary dates and December 15, 2026. The three-town import contained
9,861 complete observations and the offline exports matched across
780 rows. Four cells inside the European crop had complete weather
coverage and four outside its edges returned only calculated daylight.
[Self-hosted shortlist evidence](../specs/european-climate-explorer-follow-on.md#self-hosted-ifs-acceptance)

The 19-cell comparison through 2025 contained 62,453 complete cell-days
and produced identical 4,940-row offline reports. The nine- and five-year
December shortlists verified seven and six towns respectively. All 217
checked town-days matched their native cells.
[Self-hosted discovery evidence](../specs/european-climate-explorer-follow-on.md#self-hosted-ifs-discovery)

The public S3 inventory reproduced the operator’s 237-object, 778.7 GiB
source total and the regional block count logged for the two radiation
objects. The installed size and free space can be checked on Ubuntu if
needed. [IFS storage evidence](../specs/european-climate-explorer-follow-on.md#archive-feasibility) ·
[Ubuntu host checks](../../open_meteo_deployment/README.md#verify-the-archive)

## Historical ERA5 pilot baseline

Endpoint acceptance on 2026-12-16 included complete Sanremo boundary diagnostics
and 1,095 unique rows across Nice, Sanremo and Genoa.
[Live archive verification](../specs/european-climate-explorer-spec.md#live-archive-verification)

The December report and CSV were
replayed from the existing Mac cache with `OPEN_METEO_BASE_URL` unset. Nice and
Sanremo tied at 22 sunny days and Genoa had 13, with 31/31 valid days for that
metric at each location.

In the recorded plan baseline, 56 tests passed with 100% reported branch
coverage. Ruff, ty and all five import contracts passed.
Compose v5.8.1 rendered the bootstrap profile using the checked-in examples.
Git ignored sample paths under `.tmp/` and `.sunward-cache/` and the local dotenv
paths. Neither Parquet nor Open-Meteo archive files are tracked. The documented
server staging and serving directories are outside the checkout.

| Pilot requirements and checks | Evidence and remaining work |
| --- | --- |
| R1, AC1 | Accepted deployment and documented bind mounts. Compose config rechecked above. |
| R2–R4, AC2–AC3 | Diagnostics cover exact Sanremo requests, response failures and coverage. P1 checks the import request, including an unset endpoint. |
| R5–R6, AC3–AC4 | Fixtures verify date keys, normal import provenance, retry limits and preservation of earlier locations. P2 verifies metric availability after invalid units, covers overlapping incomplete imports and checks the recovered comparison. |
| R7, AC5 | Deployment evidence and local ignore checks above. |
| R8–R10, R13, AC6–AC7, AC10 | Fixtures cover period modes, threshold override and most boundaries. P3 adds exact report/export parity and isolates boundary effects. PC1 closes the fresh-checkout walkthrough. |
| R11–R12, R14, AC8–AC9 | Fixtures cover ties, incomplete ranks and shared cells. P3 exercises the full ranking fixture before a null is introduced and checks both shared identities. Live evidence is recorded in the deployment handoff. |

## Earlier ERA5 execution order

- P1–P3 use the existing archive fixtures. Coordinate edits to those fixtures
  and complete all three before PC1. H1 can run alongside pilot closeout.
- The shortlist history runs through H1, H1A, H2 and H3. H2 also depends on
  P1 and P2. Archive preparation and client import use the same verified date
  and field contract. H3 uses the comparison behavior verified in P3.
- G1 can start after H1 records candidate sources and the field contract.
  Its bounded study can proceed while the operator verifies the historical
  endpoint. G2 joins both tracks by checking a tile against H3's metrics
  before running the full grid. G3 consumes those results and GC1 verifies
  the workflow.
- X1–X4 are later additions. Their entry conditions are listed with each item.

## Pilot closeout

### P1 — Verify the import command's archive contract

- [x] `P1` Close the request and validation portions of AC2–AC3.

**Entry** · Existing HTTPX fixture harness. **Size** · S. **Targets** ·
`tests/unit/test_archive_cli.py` and `tests/unit/test_pilot_failures.py`.

- [x] `P1-AC1` Assert the import request uses only the configured host and
  `/v1/archive`, with both coordinates, inclusive dates, all six fields and
  the exact ERA5, UTC and elevation settings. Assert invalid or reversed dates
  fail in `import` before sending a request. Retain the existing invalid
  shortlist coverage. With the variable unset, a valid import invocation fails
  with the setting name before retrieval. P3 verifies offline comparison with
  the same setting unset.
- [x] `P1-V1` Run `uv run pytest --no-cov tests/unit/test_archive_cli.py tests/unit/test_pilot_failures.py`
  from the root. Reuse the diagnostic and invalid-shortlist fixtures for AC2–AC3.

### P2 — Preserve cached observations during an incomplete reimport

- [x] `P2` Close the overlapping refresh and recovery case under R5–R6 and AC4.

**Entry** · Existing Parquet cache and import fixture harness. **Size** · M.
**Targets** · `features/climate/adapters/cache.py` under `src/sunward/`,
`features/climate/application.py` for any conflict reporting, and
`tests/unit/test_pilot_failures.py`.

The current row replacement can overwrite previously validated results with
nulls. A temporary synthetic cache reproduced this when a second response
replaced measured zero precipitation with null for the same key.

For an overlapping date with a different source URL, model, UTC offset or
requested or returned coordinates, reject the entire response for that
location. Keep its published file and report `provenance_conflict` with the
incoming coverage and a nonzero import exit status. Use the original
provenance to retry, or import with another dataset ID for the new provenance.
Other locations in the shortlist can still import. With matching provenance,
each validated incoming value replaces its previous value and each retained
value keeps its verified unit.

- [x] `P2-AC1` Preserve an earlier validated value when an overlapping
  response from the same source, model, UTC basis and requested/returned
  coordinates has a gap or fails field validation. Store valid incoming
  observations and keep incoming coverage and failures visible in the import
  summary. The cache stores shared metadata and units on each row. Keep
  retained values attributed to their verified units, and preserve
  the provenance of each stored value. For a conflicting source or coordinate
  on the same key, record the disposition of the old row and the incoming
  row, the reported status and any action needed from the caller before
  changing the merge. Preserve readability of existing pilot Parquet files
  and atomic publication under the existing per-location lock.
- [x] `P2-AC2` Keep successfully persisted locations queryable through an
  interrupted import. After recovery, the keys and comparison match a
  clean, uninterrupted import. A persistent failure stops after the bounded
  retry attempts and reports elapsed time, gaps, rows and disk usage.
- [x] `P2-V1` Extend the controlled import/recovery fixtures and run
  `uv run pytest --no-cov tests/unit/test_pilot_failures.py`. Include a degraded
  same-date response over a measured zero, an invalid-unit field with and
  without an earlier valid value, a conflicting-provenance response and a
  subsequent valid refresh. Inspect stored provenance and check metric
  availability and coverage offline. Compare a recovered cache and a clean
  import, and verify an equivalent second rerun.

### P3 — Verify the complete offline comparison

- [x] `P3` Close remaining comparison evidence under AC6–AC9.

**Entry** · Existing report and archive fixtures. **Size** · S. **Targets** ·
`tests/unit/test_archive_cli.py` and `tests/unit/test_pilot_failures.py`,
with any demonstrated output gap addressed in the CLI report or climate
analysis adapter that owns it.

- [x] `P3-AC1` Assert that console and CSV agree on the shortlist, rankings,
  values and coverage. Check visible period, thresholds and reference, omit
  an imported location from the comparison shortlist, and assert 366, 29
  and two expected days for AC6's annual, leap-month and cross-year inputs.
  Use isolated synthetic cases at and on both sides of AC7's thresholds
  where aggregate counts could mask a regression. Check every count and
  temperature average, the seconds-to-hours conversion and an offline
  threshold override. Distinguish missing dates, missing inputs, partial
  values and unavailable values. Isolate the zero-daylight row to assert
  that measured zero sunshine contributes a valid zero total and one gloomy
  day while fraction-based metrics are unavailable.
- [x] `P3-AC2` Run AC8's complete A/B/C ranking under all three ranking
  metrics, then null C's precipitation and check the spec's metric-specific
  exclusion. For two locations sharing a returned cell, assert that both
  rows retain their IDs, names and requested coordinates and show the shared
  flag and ERA5 estimate attribution.
- [x] `P3-V1` Run `uv run pytest --no-cov tests/unit/test_archive_cli.py tests/unit/test_pilot_failures.py`
  from the root. Unset the endpoint and have the fixture fail if the offline
  commands attempt retrieval.

### PC1 — Close the pilot

**Entry** · P1–P3 and the recorded deployment handoff.
**Targets** · The root README and its linked deployment runbook. **Size** · S.

- [x] `PC1-V1` In a clean checkout, follow the README and runbook through
  `docker compose --env-file .version.env --env-file .env.example --profile bootstrap config --quiet`
  from `open_meteo_deployment/` after clearing inherited overrides as documented,
  then `uv sync --locked --group dev` and
  `uv run sunward --help` from the root. Reuse the controlled fixtures to
  exercise the import, offline comparison and CSV export with clearly labeled
  synthetic data. Document a copyable fixture invocation if the current
  instructions cannot reproduce that walkthrough.
- [x] `PC1-V2` From the root, run the README's Ruff format and lint checks,
  ty, import-linter, pytest with the configured coverage threshold, and
  `git diff --check`. Recheck AC5 with `git check-ignore` on sample data and
  credential paths and `git ls-files` for the tracked credential-free
  examples and absence of generated files. Record AC1–AC10 evidence and
  cite the existing live diagnostic, import and report results for AC10.

### Pilot closeout evidence

On 2026-12-16, a fresh local checkout with the task changes passed the
bootstrap Compose config check with v5.8.1 and the documented example
environment. A fresh Python 3.13 environment synced from the lock file
using the local uv package cache. The installed CLI help and version,
README synthetic import, offline comparison and export passed.

| Pilot check | Observed evidence |
| --- | --- |
| AC1 | Compose profile rendered with the documented existing serving and writable staging bind mounts. |
| AC2 | P1 checked the import host, path, exact query and invalid input handling. Import requires the endpoint, and the synthetic offline comparison passed with the endpoint unset. |
| AC3 | Diagnostic fixtures distinguished transport, HTTP, response, unit and coverage failures. Invalid units left the affected comparison input unavailable unless a validated observation was already cached. |
| AC4 | P2 checked retry and interruption behavior, exact persisted provenance, non-destructive refresh over nulls, conflict rejection, and comparison and export equality after recovery and an equivalent rerun. |
| AC5 | Git ignored sample `.om`, Parquet and dotenv paths. The two credential-free examples and version pin were tracked. There were no tracked `.om` or Parquet files. |
| AC6 | P3 checked 366-, 29- and two-day intervals, the shortlist boundary, reference and output parity with the endpoint unset. |
| AC7 | P3 isolated every threshold and zero-daylight behavior, asserted every count and temperature average, and verified partial and unavailable results and an offline threshold override. |
| AC8 | The complete A/B/C results and the incomplete C fixture matched the expected rankings under all three choices. |
| AC9 | The report and CSV preserved both identities and requested coordinates for a shared cell and showed ERA5 estimate attribution. |
| AC10 | The clean-checkout workflow passed locally. Replaying the Mac cache offline reproduced the December scores of 22, 22 and 13 sunny days and complete coverage in the report and export. See [live archive verification](../specs/european-climate-explorer-spec.md#live-archive-verification) for the diagnostic, import and acceptance evidence. |

Ruff format and lint, ty, five import contracts, 73 tests at 100% measured
branch coverage and `git diff --check` passed. The focused archive CLI and
failure suite passed all 69 cases.

## Earlier ERA5 multi-year shortlist

### H1 — Establish archive and comparison feasibility

- [x] `H1` Produce the archive feasibility record and the inputs for the
  multi-year specification.

**Entry** · Documented 2025 archive inventory and pilot CLI contract.
**Size** · M. **Targets** · `open_meteo_deployment/archive.sh` for current
constraints, the deployment evidence, and a proposed feasibility section in
the follow-on spec.

- [x] `H1-AC1` Check published inventories and the pinned image and script
  assumptions for all six fields over 2006–2025. Trace the raw inputs and
  aggregation used for the derived daily fields. Include any extra dates the
  comparison method needs and the raw chunks required at each date boundary.
  Record archive choices, transfer and peak disk estimates for staged and
  serving copies, ancillary files and rollback, and the smallest boundary
  sample the operator can use. The current endpoint evidence covers 2025.
- [x] `H1-AC2` Draft a comparison method using the same cities, ERA5 source,
  UTC rules and thresholds across all windows. Propose trailing calendar
  windows ending in 2025 (2006–2025, 2016–2025 and 2021–2025), with common
  calendar months and means per month or season across years for comparisons
  of unequal lengths. Resolve the study months, the season-year convention
  for cross-year winters and whether edge seasons need dates outside
  2006–2025 before archive preparation. Agree weighting and handling of
  incomplete seasons before H3. Retain valid and expected days and
  observed sample sizes alongside summaries.
- [x] `H1-V1` Bound discovery to the pinned source, the published inventory
  and one operator capacity check. Record the inventory and sizing inputs,
  reference date, candidate historical source, remaining unknowns, and a
  recommendation on proceeding. If the inventory or disk fit is inconclusive,
  identify the smallest boundary archive sample needed and keep the current
  pilot workflow available.

The [historical comparison and archive inventory](../specs/european-climate-explorer-follow-on.md)
record the accepted windows, winter convention and weighting, plus the
published keys, boundary padding, transfer and peak disk estimates. On
2026-12-16 the user accepted the 20-, 10- and 5-year windows, reported
100 GB available on Ubuntu and chose to start with a 10-year European
archive. The standalone runbook stages and serves one copy on port 8081. The
approximately 26 GiB whole-file bound for the sample fits the reported
budget. The operator must measure the regional footprint before the full
sync. The 20-year window remains planned after the first rollout.

### H1A — Prepare and verify the historical archive

- [ ] `H1A` Supply a repeatable archive workflow for the agreed date range.

**Entry** · H1's source recommendation, study dates agreed in the follow-on
spec and an operator-confirmed staging budget. **Size** · M. **Targets** ·
`open_meteo_deployment/archive.sh` and its callers (`start.sh`, `refresh.sh`
and `compose.yaml`) where affected, plus the deployment runbook. For a
compatible operator-supplied archive, document the setup and checks instead.

- [x] `H1A-AC1` Provide a boundary sample and full staging procedure with
  inventory checks and safe resume. Parameterize the 2025 archive script only
  if the chosen source uses its pinned layout. Keep the 2025 archive available
  while the operator verifies the historical source or retain the previous
  config and archive pair for rollback.
- [ ] `H1A-V1` Verify inventory and rerun behavior with controlled fixtures.
  If the 2025 workflow changes, replay its sample and full inventory checks.
  The operator checks both date boundaries and a leap day using the Sanremo
  CLI diagnostic. The same checks work on a staged sample or the full
  archive. For the full archive, also verify the required inventory and
  check a representative interior date.
  Record the source identity, complete coverage and matching units before H2.

The local staging fixtures verified the 22-file sample, 234-file full
inventory, pilot sample and full selections, free-space and isolation
checks, interruption recovery and equivalent reruns. Compose rendering
confirmed the separate project, loopback port and read-only serving mount.
The deployment helper also provides a single on-demand `update` command.
It fills the 2016–2025 baseline if needed, then resyncs published ERA5
files from 2026 through the current UTC year. Controlled tests cover
initial setup, repeated updates, the calendar-year boundary and activation
after a successful sync and read-only inventory check.
The deployment bundle was extracted and its Compose configuration validated
locally. All 82 tests and the local quality gate passed.

On 2026-12-16, the live Tuks endpoint returned all six fields, the
expected UTC dates and units, and Sanremo's ERA5 cell `43.75,7.75`
for `2016-01-01`, `2021-12-31..2022-01-01`, `2024-02-29`,
`2025-12-31`, and the interior date `2019-01-15`.
The Tuks checkout at `8e6edb8` pins Open-Meteo 1.9.0 image digest
`sha256:b0834b10ae23544af72de6c7f296e86b37afd6b0906ca51523e0ba1da06d7fa3`
and configures the European archive at
`/home/ondrej/no-backup-data/open-meteo/data-europe-2016-2025-v1`.
The Tuks refresh checks the required inventory before recreating the
service. The installed archive size, mount and host inventory output still
need direct verification for H1A-V1. In a separate Sanremo freshness
probe on 2026-12-16, all six fields were present for December 1–9.
December 10–16 had incomplete coverage.

### H2 — Import a verified multi-year shortlist

- [x] `H2` Populate a separate local ERA5 dataset for the shortlist over the
  verified historical interval.

**Entry** · P1 and P2, H1A's verified full archive and reachable historical
endpoint. **Size** · M.
**Targets** · Existing archive adapter, Parquet cache, CLI and runbooks.

- [x] `H2-AC1` Reuse the accepted archive and cache contracts. Use bounded
  import windows, initially via existing CLI commands if that meets the
  runtime and replay limits agreed before the full import. Set an explicit
  historical `--dataset` and use the same `--cache-dir` and dataset ID on
  import and comparison. Record the endpoint, archive revision and requested
  intervals used for the dataset. Measure time, disk use and coverage on
  Sanremo, including an overlapping rerun, before expanding to Nice and
  Genoa. Document restart behavior and any proven need for batching or
  cache changes.
- [x] `H2-V1` Compare overlapping fixture imports with a single import,
  including a leap day and dates across New Year. On the operator's endpoint,
  verify the dates, units and coverage of the historical samples, then check
  unique date keys and per-field coverage on the full shortlist before H3.

The synthetic comparison of overlapping and single imports passed. Both
caches contained 62 unique dates across New Year and February 29 and
produced identical offline reports and exports. The Sanremo trial and
per-year import used the historical CLI. On 2026-12-16 the
live Tuks boundary checks passed and the yearly imports populated
`.sunward-cache` dataset `era5-europe-2016-2025` from
`https://meteo.tuks.cz/v1/archive` using ERA5. The public response exposes
the model, source and returned coordinates. The date and Tuks checkout
above identify the observation and deployment configuration.

The Sanremo 2016 request wrote 366 fully covered days in 0.855 s and
14,341 Parquet bytes. The overlapping 2016-12-25 through 2017-01-03
request returned all 10 dates in 0.281 s. The ten calendar-year imports
for all three cities took 25.11 s in total. The resulting 241,173 bytes
of Parquet contain 10,959 unique location/date keys, 3,653 per location,
with all six fields finite and expected units on every row. The three
stable returned cells were Sanremo `43.75,7.75`, Nice `43.75,7.25`
and Genoa `44.50,9.00`.

### H3 — Compare the historical windows offline

- [x] `H3` Produce a reproducible shortlist comparison against Sanremo.

**Entry** · P3 and the agreed window, season, coverage and output
definitions in the follow-on spec. H2 unlocks the historical replay.
**Size** · M. **Targets** · Existing DuckDB metric expressions, CLI report,
and proposed multi-window export.

- [x] `H3-AC1` Use the same daily metric predicates across windows. Show
  comparable per-year or per-season summaries alongside counts, coverage and
  the Sanremo result. Make the date bounds, sample sizes and reference visible
  in the export. Specify the command and CSV fields before coding and keep
  the existing single-period command and export usable. Report ERA5 source
  and grid limitations for interpreting town-level differences.
- [x] `H3-V1` Check complete and incomplete seasons, a cross-year season
  and stable ranks against hand-calculated synthetic values. Verify that
  the same cache produces the same comparison and export offline. Run the
  README verification gate and replay the cached 2025 comparison.

The local `compare-history` command and CSV passed repeatability and
hand-calculated checks for two windows, a cross-year winter, a partial
season and tied ranks. A replay against the 2025 pilot cache matched all
30 December metric values and coverage counts, plus the sunny-day ranks
from the original command. The local quality gate passed with 89 tests,
100% measured branch coverage, and all five import contracts.

The verified 2016–2025 cache produced byte-identical console and CSV
output on two offline runs. The CSV had 780 data rows for both windows.
An independent count from the daily Parquet values agreed with all 78
sunny-day averages. Every applicable monthly metric had 10 or 5 complete
months. Winter metrics used 9 or 4 complete winters under the agreed
January-year convention. The 10-year winter means were 74 sunny days
in Sanremo, 73 in Nice and 56.67 in Genoa. The 5-year means were 74.5
in Sanremo, 75.25 in Nice and 57.5 in Genoa. A subsequent replay matched
all 780 rows on the original columns after the report added missing-date,
missing-input and zero-daylight counts. The expanded CSV SHA-256 was
`77409e004634a2155662bb5e4ae9056caf5562f18047d7fc802f09595f9b79c5`.

## Earlier ERA5 discovery

### G1 — Prove grid and town matching on a small region

- [ ] `G1` Establish the data and mapping contract before a Europe-wide scan.

**Entry** · H1's candidate sources and daily field contract. **Size** · M.
**Targets** · Proposed grid preparation and town-matching component and
follow-on spec.

- [ ] `G1-AC1` Agree Europe bounds, islands and coastal land-mask policy,
  native grid identifiers, gazetteer source, and the matching and distance
  rules for towns, including distance cutoffs and ties. Record source
  versions, update and usage terms, and the keys connecting cells and
  towns. Measure input/output size, elapsed time and peak memory and disk
  use on a small coastal region with shared-cell towns. Use that result to
  agree a full-run resource budget.
- [ ] `G1-V1` Compare all six daily fields for a few native cells with the
  shortlist contract at the same cell coordinates and UTC dates. Record how
  each path derives daylight and sunshine and any method or precision
  differences. Agree acceptable differences and retain a reproducible
  fixture. Inspect coastal and inland cells, shared cells and unmapped towns.
  If the data paths cannot be reconciled, resolve the comparability decision
  in the follow-on spec before G2.

The [coastal feasibility record](../specs/european-climate-explorer-follow-on.md#observed-ligurian-sample)
records a measured 20-cell API probe and exact parity on three cells using
the shortlist request settings. The reproducible [full-year tile benchmark](../specs/european-climate-explorer-follow-on.md#full-year-tile-benchmark)
extends that evidence to all 7,300 cell-days in 2025, including shared and
outside-tile town matches, and bounds the data volume of the unfiltered
staging envelope. The [GeoNames candidate study](../specs/european-climate-explorer-follow-on.md#candidate-town-coverage)
records dated snapshot hashes and measures 12,645 town-linked ERA5 cells
under its Europe rule. Focused grid tests cover exact half-cell ties,
coordinate limits and coastal shared cells. A live 2016 repeat on Tuks
covered all 7,320 cell-days, with exact parity for the same three native
centres and both in-tile towns. The
[representative European sample](../specs/european-climate-explorer-follow-on.md#representative-european-sample)
extended parity across twenty towns, including Atlantic islands, inland
locations and the Arctic. A full historical import of their 19 cells
confirmed that measured zero daylight affects fraction-based ranking in
three northern cells despite complete archive data. The eligibility policy
and full-run resource budget remain open.

### G2 — Rank eligible European cells

- [ ] `G2` Build a reproducible offline grid ranking.

**Entry** · G1's verified data path, resource budget and agreed grid contract,
plus H3's verified metrics and windows and agreed cell eligibility and
ranking rules. **Size** · Estimate after G1's benchmark.
**Targets** · Proposed grid import and cache layout and the DuckDB metric layer.

- [x] `G2-AC1` Process bounded tiles using stable cell IDs and resume from
  completed work for the same archive, grid, windows and settings. Preserve
  gaps, coverage and grid provenance. Rank eligible cells for agreed study
  windows and carry the Sanremo reference and its provenance into the result.
  The local full-size replay and the hosted nine- and five-year IFS
  comparisons verify these capabilities. Full-run evidence is tracked
  by G2-V1.
- [ ] `G2-V1` Run a bounded tile with an interruption and rerun. Check
  unique cell/date keys and compare scores, coverage and ranks against H3
  with the same candidates, dates and settings. Reconcile results against
  the G1 tolerances before running the full grid. Record completed and
  failed tiles, cell counts, eligible coverage and resource use for the full
  result before G3.

The [bounded cell workflow](../../README.md#replay-a-bounded-era5-pilot-tile)
imports explicit native centres in 20-cell requests. It records the
endpoint and archive revision, skips cells with complete cached days and
reports retryable cells. The local 21-cell fixture interrupted the second
request, then retried only the incomplete and unfinished cells. The recovered
cache has unique cell/date keys and agrees with the single-location
historical workflow on scores, coverage and rank. The historical CSV also
identifies the Sanremo reference cell and archive revision. The local
quality gate passed all 92 tests. Country and
cell eligibility, operational tile sizing and live ranking verification
remain open before a full run.

The live 20-cell Ligurian trial covered all 73,060 unique cell-days over
2016–2025. All 260 Sanremo grid metric rows matched the H3 town report on
values and coverage. A 2025 rerun skipped all 20 cached cells. A cache
profile attributed nearly all the write time to DuckDB writes. One batched
upsert per location reduced the median local replay of 7,320 captured
observations from 9.40 s to 0.28 s across three runs per version. The
live decade import took 104.59 s before the change and 11.12 s after it,
producing byte-identical Parquet for all 20 cells. The existing overlap,
partial coverage and resume tests passed after the change.

A local ranking benchmark used one Parquet file per cell over 2016–2025
and produced the 10- and 5-year rankings. On a 1,000-cell synthetic fixture,
the original implementation took 5.02 seconds and reached 701 MiB peak
process RSS. Profiling showed 129,000 per-period rows crossing from DuckDB
into Python. The revised query aggregates complete periods in DuckDB, reads
only the selected locations in 512-cell batches, and returns the same
summary rows. It took 3.72 seconds and reached 370 MiB peak RSS with
byte-identical console and CSV output on the same fixture.

The revised ranking also completed a local synthetic run on the 12,645
GeoNames Europe candidate cells. It processed 46,192,185 daily rows from
445 MB of Parquet in 45.4 seconds, reached about 1.07 GiB peak process RSS,
and wrote 3,287,700 CSV rows in an 847 MB file. This measures bounded
analysis and export. Live download throughput, coverage, archive
interpretation and final eligibility still need verification across the
full selected region.

After adding the historical observation counts, the same full-size fixture
replayed in about 50 seconds. All 3,287,700 rows matched on the original
columns, and the three new counts added 19.7 MB to the CSV. Feeding the new
schema through the live Ligurian town check reproduced the verified
shortlist and matching evidence byte-for-byte.

### G3 — Turn ranked cells into a town shortlist

- [ ] `G3` Export a reproducible discovery shortlist for offline comparison.

**Entry** · G2's verified full cell results, G1's matching contract and agreed
town selection rules, including cutoffs and ties. **Size** · M.
**Targets** · Proposed town-mapping component and shortlist CSV export.

- [x] `G3-AC1` Keep town identities and coordinates distinct, show
  matched cell scores and distance, flag shared cells, and report unmatched
  records. Export the shortlist in the existing CLI's input format with
  separate matching evidence.
- [ ] `G3-V1` Check coastal and tie cases from G1. Follow the exported
  shortlist through a bounded import and comparison and verify that the
  comparison shows the expected identities, grid cells and coverage. Flag
  town matches where the imported response resolves to another cell and apply
  the agreed disposition before accepting the export.

The [town shortlist command](../../README.md#export-towns-from-ranked-cells)
uses explicit window, rank and distance settings. It exports a provisional
shortlist and retains all matching evidence. With a bounded comparison CSV,
it holds out towns that moved to another cell or lacked complete coverage.
The clean-cache synthetic round trip imported and ranked two tied cells,
kept distinct coastal towns sharing one cell, compared their observations
offline, and held out a town whose returned cell differed. Equivalent
reruns produced identical shortlist and evidence bytes.

The bounded Tuks run verified distinct GeoNames IDs for Sanremo and
Ospedaletti, each with 31/31 December 2025 days at the predicted cell
`copernicus_era5:535:751`. The two towns shared rank 7 with 24.4 sunny
days per December over 2016–2025 in the 20-cell ranking. Genoa was
outside the tile and the export recorded its cell as unranked. Both rounds
of offline verification produced byte-identical town and evidence CSVs.
The final discovery policy and full-run verification remain open.

A separate scale trial joined the 99,896 in-bounds GeoNames Europe towns
to a synthetic ranking of all 12,645 town-linked cells. The top-20 limit
produced 71 provisional towns and the evidence covered all 99,896
candidates. Two runs produced byte-identical CSVs. The first export took
0.86 seconds. Peak process RSS across both runs was about 184 MiB, and the
evidence CSV was 17.1 MB. This measures the local town join and export,
with synthetic scores in place of historical ERA5 results.
Using the full two-window ranking CSV from the G2 synthetic benchmark, the
town export took 9.7 seconds and reached about 217 MiB peak process RSS.
All candidates made the provisional list because their synthetic sunny-day
scores tied within the cutoff. The local quality gate passed all 95 tests.

### GC1 — Verify grid-to-town discovery

**Entry** · G1–G3. **Target** · Follow-on runbook and verification evidence.
**Size** · S.

- [ ] `GC1-V1` From a clean local cache, execute the documented bounded
  scan, reference comparison and town shortlist export. Record input
  provenance and matching coverage. Confirm equivalent reruns and that the
  results can be queried offline. Link the full-run coverage and resource
  evidence from G2 and the shortlist round-trip from G3. Run the README
  verification gate and `git diff --check`.

The controlled round trip is reproducible with
`uv run pytest --no-cov tests/unit/test_town_shortlist.py`. The live
Ligurian round trip verified grid import, historical ranking and the
two-town export from a clean cache. Both offline ranking runs matched
byte-for-byte. The post-change local quality gate passed 95 tests with
95.62% measured coverage and all five import contracts. Full-run evidence
still depends on the selected European scope and operating budget.

## Expanded analyses and presentation

Each item needs a defined outcome in the follow-on spec before implementation.
These items can be scoped as separate slices as their inputs become available.

| ID | Follow-on | Entry and decisions | Verification evidence |
| --- | --- | --- | --- |
| X1 | Prague reference | H2's proven import workflow. Agree whether Prague is an additional or selectable reference. | Import a sourced location, then check both reference identities and their coverage in the report and export. |
| X2 | Gloomy streaks and year-to-year reliability | [Implemented rules](../specs/european-climate-explorer-follow-on.md#year-to-year-reliability) | [December replay](#december-reliability-x2) and calendar boundary tests in `tests/unit/test_history_cli.py`. |
| X3 | SARAH-3 and station checks | H3's ERA5 baseline. Establish compatible variables, overlap dates, station selection, data rights and how each source is compared. | Compare like dates and units at a documented sample of locations and report coverage, disagreement and representativeness limits. |
| X4 | Interactive map | [B · Interactive MVP](../specs/interactive-climate-explorer-mvp-spec.md) uses an online basemap and reusable local weather data. [C · Full product](../specs/interactive-climate-explorer-full-spec.md) extends B. | Reconcile windows, thresholds, ranks and shared cells with the December export. Check repeat searches make zero weather requests and service failures leave cached comparisons usable. |
