# European Climate Explorer implementation plan

## Outcome and basis

Close the remaining pilot acceptance checks, then extend the verified shortlist
workflow to multi-year comparisons and European discovery. The pilot basis is
`SUNWARD-SPEC-001`, revision 3 at `4e66a22`. Its follow-on list identifies the
goals. The dates, methods and data sources proposed below need a follow-on
specification before they become implementation requirements.
[European Climate Explorer specification](../specs/european-climate-explorer-spec.md)

**Readiness** · Needs revision. Follow-on implementation depends on an
accepted comparison method and evidence for the historical archive and grid
sources.

**Next implementation work** · P1 and P3 use controlled responses. P2 can
start with a regression fixture and a proposal for handling provenance
conflicts. Record the rule before changing the merge. H1 can start with
published inventories and existing deployment evidence.
The operator handles Ubuntu provisioning, deployment and archive synchronization.

## Pilot baseline

Endpoint acceptance on 2026-12-16 included complete Sanremo boundary diagnostics
and 1,095 unique rows across Nice, Sanremo and Genoa.
[Deployment handoff](open-meteo-deployment-plan.md#handoff)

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

## Execution order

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

## Decisions and evidence needed

| Affected tasks | What unlocks the work | Who supplies it |
| --- | --- | --- |
| P2 cache change | Record the behavior for an overlapping key with conflicting provenance and how the import reports it. | Implementer proposes the rule. Bring any unresolved product choice to the user. |
| H1A, H2 | Agree the study dates and historical source in the follow-on spec. Confirm staging capacity on Ubuntu for H1A and acceptance of the full historical endpoint for H2. | User confirms study dates. Operator confirms capacity and endpoint. |
| H3 | Agree the window and season conventions, weighting, eligibility and output contract in the follow-on spec. | User confirms the comparison method. Implementer records the contract. |
| G2, G3, GC1 | Accept G1's source, grid and matching contract and the cell ranking rules and resource limits before G2. Confirm how ranked cells become a town shortlist, including how to handle a different returned cell, before G3. | Implementer supplies the benchmark and source evidence. User confirms discovery rules. |

## Pilot closeout

### P1 — Verify the import command's archive contract

- [ ] `P1` Close the request and validation portions of AC2–AC3.

**Entry** · Existing HTTPX fixture harness. **Size** · S. **Targets** ·
`tests/unit/test_archive_cli.py` and `tests/unit/test_pilot_failures.py`.

- [ ] `P1-AC1` Assert the import request uses only the configured host and
  `/v1/archive`, with both coordinates, inclusive dates, all six fields and
  the exact ERA5, UTC and elevation settings. Assert invalid or reversed dates
  fail in `import` before sending a request. Retain the existing invalid
  shortlist coverage. With the variable unset, a valid import invocation fails
  with the setting name before retrieval. P3 verifies offline comparison with
  the same setting unset.
- [ ] `P1-V1` Run `uv run pytest --no-cov tests/unit/test_archive_cli.py tests/unit/test_pilot_failures.py`
  from the root. Reuse the diagnostic and invalid-shortlist fixtures for AC2–AC3.

### P2 — Preserve cached observations during an incomplete reimport

- [ ] `P2` Close the overlapping refresh and recovery case under R5–R6 and AC4.

**Entry** · Existing Parquet cache and import fixture harness. **Size** · M.
**Targets** · `features/climate/adapters/cache.py` under `src/sunward/`,
`features/climate/application.py` for any conflict reporting, and
`tests/unit/test_pilot_failures.py`.

The current row replacement can overwrite previously validated results with
nulls. A temporary synthetic cache reproduced this when a second response
replaced measured zero precipitation with null for the same key.

- [ ] `P2-AC1` Preserve an earlier validated value when an overlapping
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
- [ ] `P2-AC2` Keep successfully persisted locations queryable through an
  interrupted import. After recovery, the keys and comparison match a
  clean, uninterrupted import. A persistent failure stops after the bounded
  retry attempts and reports elapsed time, gaps, rows and disk usage.
- [ ] `P2-V1` Extend the controlled import/recovery fixtures and run
  `uv run pytest --no-cov tests/unit/test_pilot_failures.py`. Include a degraded
  same-date response over a measured zero, an invalid-unit field with and
  without an earlier valid value, a conflicting-provenance response and a
  subsequent valid refresh. Inspect stored provenance and check metric
  availability and coverage offline. Compare a recovered cache and a clean
  import, and verify an equivalent second rerun.

### P3 — Verify the complete offline comparison

- [ ] `P3` Close remaining comparison evidence under AC6–AC9.

**Entry** · Existing report and archive fixtures. **Size** · S. **Targets** ·
`tests/unit/test_archive_cli.py` and `tests/unit/test_pilot_failures.py`,
with any demonstrated output gap addressed in the CLI report or climate
analysis adapter that owns it.

- [ ] `P3-AC1` Assert that console and CSV agree on the shortlist, rankings,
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
- [ ] `P3-AC2` Run AC8's complete A/B/C ranking under all three ranking
  metrics, then null C's precipitation and check the spec's metric-specific
  exclusion. For two locations sharing a returned cell, assert that both
  rows retain their IDs, names and requested coordinates and show the shared
  flag and ERA5 estimate attribution.
- [ ] `P3-V1` Run `uv run pytest --no-cov tests/unit/test_archive_cli.py tests/unit/test_pilot_failures.py`
  from the root. Unset the endpoint and have the fixture fail if the offline
  commands attempt retrieval.

### PC1 — Close the pilot

**Entry** · P1–P3 and the recorded deployment handoff.
**Targets** · The root README and its linked deployment runbook. **Size** · S.

- [ ] `PC1-V1` In a clean checkout, follow the README and runbook through
  `docker compose --env-file .version.env --env-file .env.example --profile bootstrap config --quiet`
  from `open_meteo_deployment/` after clearing inherited overrides as documented,
  then `uv sync --locked --group dev` and
  `uv run sunward --help` from the root. Reuse the controlled fixtures to
  exercise the import, offline comparison and CSV export with clearly labeled
  synthetic data. Document a copyable fixture invocation if the current
  instructions cannot reproduce that walkthrough.
- [ ] `PC1-V2` From the root, run the README's Ruff format and lint checks,
  ty, import-linter, pytest with the configured coverage threshold, and
  `git diff --check`. Recheck AC5 with `git check-ignore` on sample data and
  credential paths and `git ls-files` for the tracked credential-free
  examples and absence of generated files. Record AC1–AC10 evidence and
  cite the existing live diagnostic, import and report results for AC10.

## Multi-year shortlist

### H1 — Establish archive and comparison feasibility

- [ ] `H1` Produce the archive feasibility record and the inputs for the
  multi-year specification.

**Entry** · Documented 2025 archive inventory and pilot CLI contract.
**Size** · M. **Targets** · `open_meteo_deployment/archive.sh` for current
constraints, the deployment evidence, and a proposed feasibility section in
the follow-on spec.

- [ ] `H1-AC1` Check published inventories and the pinned image and script
  assumptions for all six fields over 2006–2025. Trace the raw inputs and
  aggregation used for the derived daily fields. Include any extra dates the
  comparison method needs and the raw chunks required at each date boundary.
  Record archive choices, transfer and peak disk estimates for staged and
  serving copies, ancillary files and rollback, and the smallest boundary
  sample the operator can use. The current endpoint evidence covers 2025.
- [ ] `H1-AC2` Draft a comparison method using the same cities, ERA5 source,
  UTC rules and thresholds across all windows. Propose trailing calendar
  windows ending in 2025 (2006–2025, 2016–2025 and 2021–2025), with common
  calendar months and means per month or season across years for comparisons
  of unequal lengths. Resolve the study months, the season-year convention
  for cross-year winters and whether edge seasons need dates outside
  2006–2025 before archive preparation. Agree weighting and handling of
  incomplete seasons before H3. Retain valid and expected days and
  observed sample sizes alongside summaries.
- [ ] `H1-V1` Bound discovery to the pinned source, the published inventory
  and one operator capacity check. Record the inventory and sizing inputs,
  reference date, candidate historical source, remaining unknowns, and a
  recommendation on proceeding. If the inventory or disk fit is inconclusive,
  identify the smallest boundary archive sample needed and keep the current
  pilot workflow available.

### H1A — Prepare and verify the historical archive

- [ ] `H1A` Supply a repeatable archive workflow for the agreed date range.

**Entry** · H1's source recommendation, study dates agreed in the follow-on
spec and an operator-confirmed staging budget. **Size** · M. **Targets** ·
`open_meteo_deployment/archive.sh` and its callers (`start.sh`, `refresh.sh`
and `compose.yaml`) where affected, plus the deployment runbook. For a
compatible operator-supplied archive, document the setup and checks instead.

- [ ] `H1A-AC1` Provide a boundary sample and full staging procedure with
  inventory checks and safe resume. Parameterize the 2025 archive script only
  if the chosen source uses its pinned layout. Keep the 2025 archive available
  while the operator verifies the historical source or retain the previous
  config and archive pair for rollback.
- [ ] `H1A-V1` Verify inventory and rerun behavior with controlled fixtures.
  If the 2025 workflow changes, replay its sample and full inventory checks.
  The operator checks both date boundaries and a leap day on the staged
  sample using the Sanremo CLI diagnostic. After staging the full archive,
  verify its required inventory, repeat the diagnostics on the serving
  endpoint and check a representative interior date outside the sample.
  Record the source identity, complete coverage and matching units before H2.

### H2 — Import a verified multi-year shortlist

- [ ] `H2` Populate a separate local ERA5 dataset for the shortlist over the
  verified historical interval.

**Entry** · P1 and P2, H1A's verified full archive and reachable historical
endpoint. **Size** · M.
**Targets** · Existing archive adapter, Parquet cache, CLI and runbooks.

- [ ] `H2-AC1` Reuse the accepted archive and cache contracts. Use bounded
  import windows, initially via existing CLI commands if that meets the
  runtime and replay limits agreed before the full import. Set an explicit
  historical `--dataset` and use the same `--cache-dir` and dataset ID on
  import and comparison. Record the endpoint, archive revision and requested
  intervals used for the dataset. Measure time, disk use and coverage on
  Sanremo, including an overlapping rerun, before expanding to Nice and
  Genoa. Document restart behavior and any proven need for batching or
  cache changes.
- [ ] `H2-V1` Compare overlapping fixture imports with a single import,
  including a leap day and dates across New Year. On the operator's endpoint,
  verify the dates, units and coverage of the historical samples, then check
  unique date keys and per-field coverage on the full shortlist before H3.

### H3 — Compare the historical windows offline

- [ ] `H3` Produce a reproducible shortlist comparison against Sanremo.

**Entry** · P3, H2 and the agreed window, season, coverage and output
definitions in the follow-on spec.
**Size** · M. **Targets** · Existing DuckDB metric expressions, CLI report,
and proposed multi-window export.

- [ ] `H3-AC1` Use the same daily metric predicates across windows. Show
  comparable per-year or per-season summaries alongside counts, coverage and
  the Sanremo result. Make the date bounds, sample sizes and reference visible
  in the export. Specify the command and CSV fields before coding and keep
  the existing single-period command and export usable. Report ERA5 source
  and grid limitations for interpreting town-level differences.
- [ ] `H3-V1` Check complete and incomplete seasons, a cross-year season
  and stable ranks against hand-calculated synthetic values. Verify that
  the same cache produces the same comparison and export offline. Run the
  README verification gate and replay the cached 2025 comparison.

## European discovery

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

### G2 — Rank eligible European cells

- [ ] `G2` Build a reproducible offline grid ranking.

**Entry** · G1's verified data path, resource budget and agreed grid contract,
plus H3's verified metrics and windows and agreed cell eligibility and
ranking rules. **Size** · Estimate after G1's benchmark.
**Targets** · Proposed grid import and cache layout and the DuckDB metric layer.

- [ ] `G2-AC1` Process bounded tiles using stable cell IDs and resume from
  completed work for the same archive, grid, windows and settings. Preserve
  gaps, coverage and grid provenance. Rank eligible cells for agreed study
  windows and carry the Sanremo reference and its provenance into the result.
- [ ] `G2-V1` Run a bounded tile with an interruption and rerun. Check
  unique cell/date keys and compare scores, coverage and ranks against H3
  with the same candidates, dates and settings. Reconcile results against
  the G1 tolerances before running the full grid. Record completed and
  failed tiles, cell counts, eligible coverage and resource use for the full
  result before G3.

### G3 — Turn ranked cells into a town shortlist

- [ ] `G3` Export a reproducible discovery shortlist for offline comparison.

**Entry** · G2's verified full cell results, G1's matching contract and agreed
town selection rules, including cutoffs and ties. **Size** · M.
**Targets** · Proposed town-mapping component and shortlist CSV export.

- [ ] `G3-AC1` Keep town identities and coordinates distinct, show
  matched cell scores and distance, flag shared cells, and report unmatched
  records. Export the shortlist in the existing CLI's input format with
  separate matching evidence.
- [ ] `G3-V1` Check coastal and tie cases from G1. Follow the exported
  shortlist through a bounded import and comparison and verify that the
  comparison shows the expected identities, grid cells and coverage. Flag
  town matches where the imported response resolves to another cell and apply
  the agreed disposition before accepting the export.

### GC1 — Verify grid-to-town discovery

**Entry** · G1–G3. **Target** · Follow-on runbook and verification evidence.
**Size** · S.

- [ ] `GC1-V1` From a clean local cache, execute the documented bounded
  scan, reference comparison and town shortlist export. Record input
  provenance and matching coverage. Confirm equivalent reruns and that the
  results can be queried offline. Link the full-run coverage and resource
  evidence from G2 and the shortlist round-trip from G3. Run the README
  verification gate and `git diff --check`.

## Expanded analyses and presentation

Each item needs a defined outcome in the follow-on spec before implementation.
These items can be scoped as separate slices as their inputs become available.

| ID | Follow-on | Entry and decisions | Verification evidence |
| --- | --- | --- | --- |
| X1 | Prague reference | H2's proven import workflow. Agree whether Prague is an additional or selectable reference. | Import a sourced location, then check both reference identities and their coverage in the report and export. |
| X2 | Gloomy streaks and year-to-year reliability | H3's window and coverage definitions. Specify streak handling across gaps and season boundaries and how reliability is summarized. | Use synthetic years with consecutive gloomy days, a missing day and a cross-year streak. Assert streak lengths, eligible years and sample sizes. |
| X3 | SARAH-3 and station checks | H3's ERA5 baseline. Establish compatible variables, overlap dates, station selection, data rights and how each source is compared. | Compare like dates and units at a documented sample of locations and report coverage, disagreement and representativeness limits. |
| X4 | Interactive map | G3's stable town and cell exports. Agree the offline delivery format and controls. | Load the same result offline and check that selected windows, thresholds, displayed ranks and shared cells agree with the export. |
