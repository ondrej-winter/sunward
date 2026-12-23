# Interactive climate explorer MVP implementation plan

**Complete · Planned 2026-12-22 · Verified 2026-12-23**

Build the [accepted MVP, SUNWARD-SPEC-003 revision 1](../specs/interactive-climate-explorer-mvp-spec.md)
at `bda2915`. Start with a December search from cold launch, then make the
search configurable, explain it on the map, save it and extend the weather
cache on demand. The first useful result is a ranked list from the existing
observations with the weather endpoint disabled.

**Run locally** with `uv run sunward explore` after [setup](../../README.md#run-the-local-explorer).
T01–T18, CP1–CP4 and the [handoff](#final-handoff) are complete.
The owner confirmed the stack below.
T03 records query cost, T12–T13 cover the provider and zoom levels,
and T17 records the measured automatic transfer policy.
The spec remains authoritative for R1–R16, AC1–AC15 and P1–P4. Leave
[product C](../specs/interactive-climate-explorer-full-spec.md), forecasts,
multi-user hosting, server changes, a Europe-wide preload, release automation
and offline maps outside this plan. Keep the existing CLI independently usable.

## Decisions and boundaries

| Area | Implementation |
| --- | --- |
| Confirmed runtime | Python 3.13, FastAPI and Uvicorn on loopback. One command opens the default Mac browser. Serve the built React and TypeScript app locally. Vite and Node are for development and building only. |
| Confirmed map and storage | MapLibre GL JS for rendering. DuckDB over the existing Parquet weather files. A separate SQLite file for personal work. |
| Entry point | Use `uv run sunward explore` in [commands.py](../../src/sunward/adapters/inbound/cli/commands.py). Keep the generic CLI shell feature-agnostic. Use a single local process, bounded background workers and short status polls. |
| Code boundaries | Under `src/sunward/`, compose in `bootstrap/`, add `adapters/inbound/web/` for HTTP and `features/explorer/{domain,application,adapters}/` for search rules, use cases and infrastructure. Depend on climate in one direction. Keep HTTP, SQL and files out of domain logic. Extend the [import contracts](../../pyproject.toml) to protect the web boundary. |
| UI | Put source in `web/`, lock npm dependencies and build local assets into an ignored directory served by Python. Keep map code behind a provider configuration. Bundle controls, icons and styling so only the basemap needs an external host. |
| State | Store versioned personal records under `~/Library/Application Support/Sunward/`, with a test override. Keep the job journal and disposable derived indexes separate from personal records. Retain the current CLI cache root and dataset markers. |

**Search contract.** The server validates a versioned query and returns effective
geography, stay dates, coverage and a result ID. Key results by query, catalogue,
source, rule versions and observed data generation. Get pages, map features and
detail from that same result. Keep selection by town ID. Superseded responses
cannot replace a newer search. A changed input or expired result requires
recomputation or a visible stale state. The browser never calculates a second
rank. Separate read-only preview and evaluation from opening a town and explicitly
starting or resuming an import. Validate source and scope again on the server.

**Work order** — T01–T03 → CP1 → T04–T10 → CP2 → T11–T14 → CP3 →
T15–T18 → CP4 → final handoff. Use sequential changes because the query,
fixtures and UI evolve together. Each task gives its size, prerequisites,
targets and spec basis. Below, `climate/` means [src/sunward/features/climate/](../../src/sunward/features/climate/).
Record evidence, failures and the next action under the relevant task or
checkpoint. Check a parent only after its children pass.

## Verification setup

- From the repository root use `uv sync --locked --group dev` after updating
  dependencies and locks. For focused Python cases use `uv run pytest --no-cov`
  with the relevant test paths under `tests/`. Use the full [Makefile](../../Makefile)
  gate at handoff. Its lint and format steps can edit files, so inspect the diff.
- See [browser verification](../../README.md#verify-the-explorer) for the UI
  build, type, unit and browser commands. Keep
  reproducible small cases in tests, the real study replay opt-in and large
  outputs in ignored scratch space. Separate browser tile counts from weather
  attempts counted at the Python HTTP transport, including failures and retries.
- Use isolated temporary workspaces and a controlled archive for writes,
  interruption and fault injection. Never clear or extend the December baseline
  during acceptance. Restrict live checks to ordinary interactive map use and
  the bounded T17 measurement. Never send the AC11 bulk workload to Tuks.

## First slice · Browse cached December results

### T01 · Pin the replay inputs

S · No prerequisite · R3, R5, R13, AC10, AC13 · Study files and replay tests.

- [x] `T01` — Establish the offline baseline and request counter.
  - [x] `T01-A` — Resolve the [December study](european-climate-explorer-plan.md#december-reliability-x2)
    under `.sunward-cache/discovery-europe-no-fr-es-december/`. Check `scope.json`,
    `evidence.csv`, `cells.csv`, `analysis/cache-audit.json` and the grid marker.
    Require `ifs-europe-no-fr-es-december`, `https://meteo.tuks.cz/v1/archive`,
    O1280 and `tuks-ifs-observed-2026-12-17`. Fail visibly on drift.
  - [x] `T01-V` — With weather calls trapped and the endpoint unset, run the
    [README reliability comparison](../../README.md#compare-year-to-year-reliability-offline)
    with a fresh `--csv` destination in `.tmp/`. Reconcile all 60,802 window/cell
    rows by key against `analysis/december-reliability.csv`. Prove the counter
    catches a deliberately attempted request against a stub.

**T01 evidence · December 22.** `uv run pytest --no-cov tests/replay_december.py`
passed all three cases. All 60,802 keyed rows matched, the offline transport
recorded zero requests and a separate deliberate attempt was detected.

**Planning evidence, December 22.** Both December 16 GeoNames files under
`.tmp/geonames-g1.hZiZie/` matched the hashes in `scope.json`. Counting qualifying
years in the CLI export, joining matched towns and summing cached sunshine
and rain for the passing cells reproduced both AC13 tables. The checks below
record browser replay, request counts and recovery separately.

Make the input directory configurable. If absent, recover the matching snapshot.
A newer catalogue needs a separate identity. The filtered CSV cannot restore
French or Spanish towns. Missing study files block exact replay only.

### T02 · Open the app and inspect one cached cell

M · T01 sample and counter · R1, R13, AC1 · CLI, bootstrap, web adapter, `web/`,
`pyproject.toml`, generated locks, `.gitignore` and README.

- [x] `T02` — Install and build once, then launch the local app in one action.
  - [x] `T02-A` — Bind only to loopback, open after readiness, show a usable URL
    if browser opening fails and release the port on stop. Enforce local host
    and same-origin mutation checks. Expose no arbitrary file or URL inputs.
    Display cached Sanremo December coverage or a specific missing-input message.
  - [x] `T02-V` — Cold launch on the Mac without a Node process or Tuks,
    stop and relaunch. Check CLI help, invalid host/origin rejection, a missing
    build with repair instructions and zero weather calls.
  - [x] `T02-TOOLS` — Define, run and document locked install, typecheck,
    production build, component tests and a Playwright smoke test against the
    Python-served build. Use the README commands recorded below.
    Use simulated tiles in automation. Retain a real Mac browser check.

**T02 evidence · December 22.** Three web tests, CLI help and an offline
real-cache status check passed. A cold launch opened Safari with 31/31
Sanremo days. Fixed the Control-C traceback and verified same-port restart
and exit 0. In web/, npm ci, npm run typecheck, npm test, npm run build
and npm run e2e passed. Chromium showed the status at 390 and 1440 px
with no unexpected requests or console errors. See the [commands](../../README.md#run-the-local-explorer).

### T03 · Rank the December study in the browser

M · T02 working shell · R1, R7, R9, R13, AC10 · Explorer query adapter, list,
`climate/adapters/{analysis,history,cache}.py`.

- [x] `T03` — Run the two unfiltered December windows locally with no preferences.
  - [x] `T03-A` — Read observations in bounded batches, compute once per cell,
    join towns and page the list with deterministic ties. Show mean pleasant
    winter days, coverage, metric rank, distinct cells and town totals. Reference
    Sanremo by GeoNames ID `3167777` and cell `ecmwf_ifs:o1280:656:57`.
  - [x] `T03-V` — Time one cold search, repeat, page and sort on the Mac.
    Record latency, peak memory and payload sizes. Switch windows mid-request
    and confirm the later choice wins. If repeated scans block browsing, reuse
    bounded per-occurrence results and invalidate on file replacement, including
    CLI writes. Compare cold and warm outputs before retaining that optimization.

**T03 evidence · December 22.** The opt-in API replay measured 8.037 s
cold, 0.009 s warm and 6,044 bytes for the first page. Peak process RSS
including pytest and the comparison CSV was 627,572,736 bytes. Reuse the
last generation in memory and invalidate on published file replacements.
Four Chromium checks passed including paging, name sort, keyboard lookup,
a corrected singular count, and a delayed response after changing windows.

**CP1 · T01–T03**

- [x] `CP1` — Compare the browser's underlying result with T01 by cell and
  window, allowing only CLI display rounding. Expect 77,099 towns, 30,401
  cells and 8,481,879 unique cell-days across the nine Decembers. In each
  window expect 30,284 ranked cells and 117 with undefined fractions.
  Sanremo totals are 11 and 6 days. A changed revision
  reports separate coverage. Record zero weather attempts throughout.

**CP1 evidence · December 22.** The offline API replay matched all
60,802 cell/window keys against the CLI export across 77,099 distinct towns
per window. Both windows returned 30,284 ranked cells, Sanremo totals 11/6
and no weather attempts. A separate bounded DuckDB scan counted 279 unique
UTC dates per cell, 8,481,879 rows in all. A changed marker returned a
separate-coverage error in the isolated API test.

## Search rules and explanations

### T04 · Select towns and apply geography

M · CP1 identities · R3, R16, AC2 · Catalogue adapter, area controls, preferences,
[GeoNames probe](../../scripts/probe_geonames_cells.py), `climate/grid.py`.

- [x] `T04` — Reuse the probe's matching logic in importable code and retain its CLI.
  - [x] `T04-A` — Index the full dated European populated-place catalogue by ID,
    name, country, feature code and point. Search by name and disambiguate by
    country and coordinates. Attribute GeoNames CC BY 4.0.
    Record hashes, date, archive bounds, grid and 25 km cutoff. Show unmatched
    reasons. Apply Europe, country or supplied bounds and FR/ES exclusions
    including islands to towns before selecting distinct cells.
  - [x] `T04-V` — Exercise duplicate names, cross-border cells, excluded islands,
    out-of-bounds towns and centres, and cutoff edges. Persist changed defaults
    in SQLite. Override once and reopen a fresh query. Reproduce CP1 IDs using
    the original defaults. T13 connects bounds to the live viewport.

**T04 evidence · December 22.** The refactored probe produced byte-identical
scope JSON and evidence CSV. Matching from the dated inputs reproduced
all 78,639 ID/cell/status triples, including 77,099 matches. The full
offline API comparison passed with SUNWARD_GEONAMES set. Unit checks cover
shared cross-border cells, islands, duplicates, cutoff and bounds. Chromium
verified inclusion, default changes, reload and visible unmatched reasons
in an isolated workspace. All five browser cases passed. T13 still owns
the map's Apply action.

### T05 · Preview and apply stays

M · T04 scoped query · R4, R8, P1, AC3 · Explorer calendar, query and date editor.

- [x] `T05` — Share one UTC occurrence generator across preview, scoring and retrieval.
  - [x] `T05-A` — Support individual or multiple months, seasons, inclusive
    recurring ranges and fixed dates or intervals. Show effective dates,
    independent windows, expected counts, skipped leap endpoints and archive
    limits. Include only whole occurrences, label cross-year stays by end
    year and include February 29 inside a stay when present. Distinguish
    a fixed single occurrence from multi-year history.
    Default to alternatives. Require an unambiguous contiguous range for grouping.
  - [x] `T05-V` — Check AC3 in preview and query output. Expect 9/5 Decembers,
    8/4 winters and 8/4 end-year-labelled 17-day stays, no full winter in
    one year, two recurring leap days in nine years and one fixed 2024 leap
    day. Reject reversed fixed dates. Never silently clip a stay.

**T05 evidence · December 22.** Eleven calendar cases and an API test comparing
preview with applied effective periods passed, including AC3 boundaries.
The full December API replay still matches. Six Chromium cases passed,
including seasonal and recurring previews, leap-day skips, disabled
invalid ranges and applying one fixed date. The last elapsed UTC day is
a selection limit only. Actual coverage is reported independently.

### T06 · Define weather conditions and coverage

M · T05 dates · R5, R7, AC4 · Measure editor, explorer aggregation,
`climate/domain.py`, `climate/adapters/{analysis,archive}.py`.

- [x] `T06` — Register versioned measures with units, inputs, operators,
  aggregation, coverage and editable thresholds. Allow only known expressions.
  - [x] `T06-A` — Implement the complete [R5 table](../specs/interactive-climate-explorer-mvp-spec.md#what-counts-as-a-match)
    using [existing predicates](../specs/european-climate-explorer-spec.md#metric-definitions).
    Include dry days, rain totals, temperature ranges and extremes, and
    same-day conjunctions. Count valid and expected days per measure. Keep
    missing dates, missing inputs, zero daylight and real zero distinct.
  - [x] `T06-V` — Check each measure with hand-calculated totals, unit conversions
    and exact boundaries before rounding. Replay AC4 including split-day failure,
    0.9 vs 1 mm and missing or duplicate hourly readings. Require 24 verified
    UTC hours for IFS extrema. Preserve independent rainfall and ERA5 CLI results.

**T06 evidence · December 22.** All 17 initial measures passed known totals.
The daily test covered 50%, 15 °C, 0.9 vs 1 mm and conditions on separate
days. The CLI suite covers incomplete and duplicate hourly extrema alongside
valid rain. All 150 Python tests passed at 95.71% coverage. Full API
replay still matched. Seven Chromium cases passed, including switching
to precipitation and adding a custom fourth condition. T07 adds the
longest-run measure on its own sunshine sample.

### T07 · Inspect reliability by occurrence

M · T06 daily values · R6–R7, P2, AC5–AC6 · Explorer statistics and annual detail.

- [x] `T07` — Offer mean, median, favourable and unfavourable extremes,
  percentile and target frequency for each measure.
  - [x] `T07-A` — Weight complete occurrences equally. Show annual values,
    all tied years, direction, population deviation, counts, percentages and
    sample/expected sizes as historical evidence. Show partial summaries
    without deciding incomplete criteria. Empty samples are unavailable.
    Count gloomy runs on their own continuous sunshine evidence.
  - [x] `T07-V` — For AC5 verify 2, 2, both minima, √3.6, 3/5 and p90 of
    4.2, reverse rainfall direction and remove a year. For AC6 verify a run
    of two across New Year versus one in each month, zero daylight and a
    missing sunshine day per [X2](../specs/european-climate-explorer-follow-on.md#year-to-year-reliability).

**T07 evidence · December 22.** The AC5 case passed all six summaries,
including p90 of 4.2 and tied minima. A four-of-five sample retained
its zero total without a rank. The AC6 fixture produced 2/1/1 days
and withheld the incomplete run. The full API replay agreed with the
CLI annual series. Chromium displayed Sanremo at 4/9 (44.44%), all
three worst years and population deviation.

### T08 · Explain qualification and ranking

M · T07 summaries · R7–R9, P3, AC7 · Rule editor, scoring, list and breakdown.

- [x] `T08` — Evaluate mandatory rules and binary preferences within one stay.
  - [x] `T08-A` — Show actual, target, pass/fail/unknown, importance, earned
    weight and total. A known mandatory failure wins over any unknown.
    Otherwise unknown requirements withhold eligibility. Missing preferences
    preserve eligibility but withhold the score. Support near-miss visibility,
    insufficient evidence and a true empty state. Recompute edits locally.
  - [x] `T08-V` — Exercise AC7, including critical preference versus failed
    requirement, weight reversal, missing inputs, 3/4 = 75 and no preferences.
    Check unrounded competition ranks once per cell, tied towns ordered by
    name then ID, separate town totals and direct metric sorting that preserves
    preference rank. Incomplete metrics get no direct rank.

**T08 evidence · December 22.** 36 focused Python tests passed, including rank reversal, unrounded ties, unknowns and preserved preference ranks. The offline mandatory replay matched all AC13 eligibility counts in both windows. Chromium opened Sanremo’s failed rule at 44.44% after showing 5,909 eligible towns. TypeScript, Vitest and build passed.

### T09 · Compare with one reference

M · T08 rule outcomes · R8–R9, R11–R12, AC9, AC14 · Reference selector,
paired computation, side-by-side view and list.

- [x] `T09` — Default to Sanremo and allow any supported town independently
  of candidate filtering. Resolve reference dates once per unique cell.
  - [x] `T09-A` — Use identical dates, definitions and units. Show raw values,
    candidate minus reference and favourable direction. Each relative rule
    chooses difference of means by default or frequency of paired wins with
    its own threshold. Pair by exact UTC interval. Show partial pairs and
    denominators, withhold incomplete comparisons and keep absolute results.
  - [x] `T09-V` — Swap 40 and 55 mm to obtain −15 and +15. Exercise every
    AC14 method change, missing reference year, mandatory conversion and strict
    equality case. Try equal sample sizes from different years. Confirm the
    reference remains usable when it fails a rule. Selecting an out-of-area
    reference must leave the candidate counts unchanged.

**T09 evidence · December 23.** 38 focused Python cases passed. AC14 covered strict ties, disjoint evidence, independent method and frequency changes, and missing reference totals. The offline relative replay matched both AC13 tables. Chromium switched to Seborga and showed 0/9 strict wins and a zero difference for Sanremo. UI typecheck, unit test and production build passed.

### T10 · Find the best qualifying month

M · T05 grouping and T09 rules · R4, R7–R9, P1, AC15 · Result reducer,
list and month controls.

- [x] `T10` — Compute one result per town and window with all monthly reasons.
  - [x] `T10-A` — Any passing month qualifies. With no pass, distinguish
    unresolved possibilities from all known failures. Exclude known failures
    from score bounds. For each possible month award unknown preferences
    their maximum only for its upper bound. Withhold overall rank if no
    complete winner exists or a higher score remains possible. Report known
    winners and possible ties separately. Omit best-by-score without preferences.
  - [x] `T10-V` — Replay AC15 in the list, including 100/0 vs 75/75, incomplete
    January, alternating failures and a grouped stay. Test an unresolved
    month capped below the winner and a month with no occurrences. Require
    an explicit displayed month for a manual metric sort or metric layer.

**T10 evidence · December 23.** 41 focused cases passed. The two-cell list fixture produced 100/0 above 75/75 and kept both winning months for the second cell. Unit cases covered alternating failures, bounded gaps and possible ties. Chromium retained Sanremo’s 100 with January unresolved while switching the displayed month. Grouped months evaluated as one stay.

**CP2 · T04–T10**

- [x] `CP2` — Repeat CP1 through the configurable search. Run both tables in
  [AC13](../specs/interactive-climate-explorer-mvp-spec.md#weather-retrieval-and-saved-work)
  including failures, unknowns, Sanremo's 4/9 and 2/5, both perfect-score sets,
  their intersections and the 2,148 tied towns. Check method switches,
  reweighting, manual sort and relaunch with no weather attempts or writes.
  Save per-window differences against the expected counts and investigate
  discrepancies before using these results for map acceptance.

**CP2 evidence · December 23.** All seven real-study replays passed in 46.95 s, including the original CLI and exact annual results. Count differences from AC13 were zero in both windows, including 966/1,037/908 and 814/1,077/733 cells, 2,148 tied towns and 117 insufficient cells per window. Reweighting and a fresh app instance reproduced the same rows with zero weather attempts and unchanged cache directory timestamp. Browser tests exposed a leaked test exclusion default (5,914 towns with France included). Restoring both defaults fixed the consecutive settings and eligibility checks.

## Explore and save

### T11 · Inspect a town and its assignment

M · CP2 results · R11–R12, AC8–AC9 · Town detail, evidence reader,
`climate/adapters/towns.py` and separate town-cache markers.

- [x] `T11` — Open detail from the list with weather, annual variation,
  coverage, rule breakdown, reference and matching evidence.
  - [x] `T11-A` — Show IFS model estimate, nominal 9 km resolution, revision,
    dates, town and centre coordinates, distance, warnings and shared towns.
    Use cached cell values for predictions. Join independent town-coordinate
    checks only by compatible source, revision, identity, point, returned
    cell and covered dates. Withhold a known mismatch from results and
    comparisons while retaining both IDs and the reason for inspection.
  - [x] `T11-V` — Use Sanremo and Seborga (`3166848`), one shared cell and
    distances 2.032 and 5.242 km. Supply controlled town evidence for only
    one month and one town. Check the date label, a conflicting assignment
    and the unaffected neighbour with zero new weather requests.

**T11 evidence · December 23.** 44 focused tests passed. Controlled checks covered revision rejection, snapshot expiry, conflicting returned ID, withheld reference and unaffected shared town. Real offline replay found Sanremo’s December 2025 evidence. Chromium opened Sanremo (2.032 km) then Seborga (5.242 km), both at 1.22 days, with independent verification displayed only for Sanremo. UI typecheck, unit test and build passed.

### T12 · Connect the online basemap

S · T02 build and T11 selection · R1–R2, AC1 · MapLibre adapter and provider settings.

- [x] `T12` — Verify one replaceable provider in an ordinary interactive Mac
  session before enabling it. Start with OSMF public raster tiles.
  - [x] `T12-A` — Recheck the [tile policy](https://operations.osmfoundation.org/policies/tiles/).
    Use `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, visible linked
    [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
    attribution, normal browser identification, Referer and HTTP caching.
    No prefetch, offline pack, proxy or cache bypass. Keep search data out
    of map URLs. A map error leaves cached views usable with a separate retry.
  - [x] `T12-V` — Inspect real requests and attribution at normal and narrow
    widths. Block the host, compare two cached towns and retry after restore.
    If the client cannot comply, select another permitted online provider
    and repeat these checks before enabling the layer. Record terms and date.

**T12 evidence · December 23.** Rechecked the linked OSMF policy on 2026-12-23. Show map requests only the interactive view, with provider and credit in web/public/map.json. The initial Vite build omitted the worker, now bundled locally. On macOS, Playwright Chromium 161 received HTTP 200 for /4/9/4.png with the loopback Referer, default browser identity, no cache bypass and response max-age 88,187 s. Reviewed linked attribution at 1,280 and 390 px. The separate controlled outage retained Seborga vs Sanremo and passed retry. No tile pack or service proxy.

### T13 · Link three zoom levels to one result

M · T12 map and T04 bounds · R3, R9–R12, AC2, AC8–AC10, AC15 · Map features,
legend, paging, selection and viewport filter.

- [x] `T13` — Render regional heatmap, native cell centres and town markers.
  - [x] `T13-A` — Use discrete regional bins averaging available values
    once per represented cell. Show method, contributing and missing counts,
    leave empty areas blank and distinguish unsampled areas. Use bounded
    viewport responses even with a forced layer. Label score, measure or
    delta, month, units, direction, eligibility and gaps in text and colour.
    Share selection and detail with the list. Only Apply changes geography.
  - [x] `T13-V` — On CP2 data try Europe, a dense coast and the shared pair.
    Record payload, responsiveness, overlap and selection continuity before
    fixing automatic zoom thresholds. Force each layer, return to automatic,
    pan and explicitly apply bounds. Verify AC8 town isolation, AC9 signed
    deltas, AC15 highlighted months and one-cell counts. Check keyboard access
    and text equivalents with the map unavailable.

**T13 evidence · December 23.** 48 focused Python tests passed, including ±15 mm in list, detail, rule and map, missing reference, one-cell totals and AC15 winners. CP2 replay measured 1,436 bytes / 5 ms for worldwide bins (2,405 eligible cells), 1,768 bytes / 1 ms for coastal cells and 245,984 bytes / 4 ms for a forced 1,500-town page, excluding network and rendering. Chromium with controlled tiles kept both towns selectable and the selection through bounds changes. At zoom 10 the coast showed 34 towns on 11 cells. Use regional dots below 6, cell centres below 9 and town markers above, with overlapping markers also selectable by keyboard. Reduced regional radius after inspecting overlap. Forced layers and automatic return passed twice.

### T14 · Save and reopen personal work

M · T04 preferences and T13 view state · R16, AC12 · SQLite adapter,
saved-query schema, favourites and workspace controls.

- [x] `T14` — Create, edit, remove and reopen named searches and favourites by ID.
  - [x] `T14-A` — Snapshot applied geography and exclusions, windows, stay
    grouping, thresholds, versioned measures, criteria, weights, scoring,
    reference, per-rule methods and frequencies, view and source identities.
    Recompute from observations and disclose changed or unavailable inputs.
    Preserve unreadable versions. Use transactional upgrades with a backup
    and restore path. Weather clearing must leave personal files intact.
  - [x] `T14-V` — Run AC12 after changed defaults and relaunch. Check identical
    winners and scores on unchanged data. Try removed catalogue IDs, a new
    revision, an unsupported schema and a failed upgrade. Clear weather only
    in a disposable workspace. Verify saved items remain editable and deleted
    items stay deleted after restart.

**T14 evidence · December 23.** 53 focused tests passed, including SQLite migration backup, rollback and newer-schema preservation, removed IDs, unsupported saved versions and deletion of actual disposable weather files across app restarts. Two Chromium workflows saved and reopened the December example and separate months with mixed methods, preserving a 65% target, winning December, 100 points and a possible January tie.

**CP3 · T11–T14**

- [x] `CP3` — Follow the [December example](../specs/interactive-climate-explorer-mvp-spec.md#a-december-search)
  from conditions through map, detail and saved search. Reopen offline with
  both external hosts blocked. Verify retained settings, linked views, totals
  and zero weather attempts. Capture Mac browser and build details.

**CP3 evidence · December 23.** macOS Chromium 161 on the Vite 8.4.5 production build. With both external hosts blocked in Chromium, saved search, selected town, first rank, 5,909 towns and map outage notice survived reload after defaults changed. Verified offline server replay separately with HTTP transport blocked, including reweighting, fresh app, shared weather and map counts (2 cases, 32.13 s). No weather attempts. UI typecheck, unit test and build passed.

## Extend coverage safely

### T15 · Preview the exact gaps

M · CP3 saved queries · R13–R14, P4, AC10–AC11 · Coverage planner,
`climate/adapters/cache.py`, estimate view.

- [x] `T15` — Produce a read-only download plan for a specific action.
  - [x] `T15-A` — Validate dataset, endpoint, model, grid, revision, coordinates
    and UTC days. Union candidate and reference needs across windows. Deduplicate
    by cell/date. Find missing fields and dates within partial files, leaving
    measured zeros intact, including zero daylight. Group identical contiguous
    gaps into requests of at most 20 cells. Keep town checks separate.
  - [x] `T15-B` — Show scope, cached and missing cell-days, requests, bytes and
    time ranges with assumptions, retries and uncertainty. Use [existing traffic
    evidence](european-climate-explorer-plan.md#discovery-traffic-estimate) only
    for comparable work. Flag unknown estimates. Bind explicit start to this
    scope. Recheck gaps and require a new decision if scope grows or changes.
    Decline leaves cached exploration active.
  - [x] `T15-V` — Test complete, overlapping, sparse and incompatible inputs,
    partial fields and shared references. Model January with 31 cell-days
    already cached. Expect 8,481,848 missing. Preview, decline, pan, zoom
    and restore produce no imports. Keep automatic retrieval disabled until T17.

**T15 evidence · December 23.** 61 focused tests passed. A disposable 30,401-file copy with 31 January days seeded produced 8,481,848 missing cell-days in 13,688 batches (10.56 s preview). The 2025 batch count drops by one because 30,400 is divisible by 20. Unseeded Chromium preview reported 8,481,879 missing, then decline left Sanremo’s 1.22 cached days available. Offline replay passed with row binding validation. T15 kept automatic retrieval off until the T17 measurement.

**Follow-up · December 23.** Fixed stays and continuous historical windows
can cover more than one year. Split requests at 366-day intervals from the
original requested range, preserving the CLI tile bound and stable resume
boundaries. A controlled 368-day gap produced requests of 366 and two days.
After publishing day one, 365 and two remained. A short stay crossing New
Year still uses one contiguous request. This affects transport only.

**Mixed metadata check · December 23.** The controlled January rows stored
units in a different order from December and omitted its optional time key.
A follow-up scan repeated a cross-group duplicate check per cell and was
stopped after several minutes. Revision `d961a7d` runs one check for the
whole batch. A four-cell fixture verifies the query count and rejects a
duplicate date across groups. The updated planner reproduced the exact
13,688 approved batches on a newly seeded study copy and found no remaining
gaps on the recovered copy in 20.59 s.

### T16 · Run an approved download in the background

M · T15 immutable scope · R1, R13–R15, AC1, AC11 · Job API, worker, progress UI,
`climate/application.py`, `climate/adapters/{archive,cache}.py`.

- [x] `T16` — Execute only the confirmed remaining batches while searches stay usable.
  - [x] `T16-A` — Reuse the dataset writer lock, grid validation, bounded retries
    and atomic per-location merges. Report queued, active, written, failed
    and remaining work from actual coverage. Expose pause at batch boundaries.
    Invalidate affected results on publication. Refresh the active query
    without replacing a newer search or moving selection.
  - [x] `T16-V` — With a controlled archive test duplicate starts, competing CLI
    writer, transient and permanent failures, partial rows and switched searches.
    Check at most two retries per transient request, no lost valid fields and
    a usable list during writes. Block Tuks for an uncached month, retain a
    working map, label the gap and retry successfully.

**T16 evidence · December 23.** 67 focused tests passed. A controlled HTTP archive proved 503 retries stop after three attempts and 403 after one, partial fields remain gaps, competing writers and repeat starts are rejected, and pausing resumes at the next missing batch. An in-flight January request allowed a February search that stayed independent after publication. Chromium used separately controlled tile and job responses to verify the working map through weather outage and retry. UI checks passed.

### T17 · Measure before enabling automatic retrieval

S · T15 planner and T16 worker · R14, P4, AC11 · Traffic instrumentation,
server action policy and town-open UI.

- [x] `T17` — Review the cost of one explicitly started uncached town-cell month
  in an isolated compatible dataset before enabling the P4 path.
  - [x] `T17-A` — Record source, dates, attempts, transferred bytes, latency
    and coverage for that single Tuks sample. Document the decision and
    estimate calibration. If evidence is unavailable or inconclusive retain
    explicit start and leave automatic acceptance open.
  - [x] `T17-V` — Against the controlled archive open Seborga for January
    2025 with Sanremo sharing its cell and no January data. Fetch only
    its 31 cell-days, then none on repeat. Require estimates and explicit start
    for an extra reference cell, two months, two years, uncertain size and
    broader searches. Verify no background or viewport action grants consent.

**T17 evidence · December 23.** 2026-12-23 live sample. One explicit attempt at https://meteo.tuks.cz/v1/archive for ecmwf_ifs:o1280:656:57, January 1–31 2025, in a temporary compatible dataset returned HTTP 200 in 0.290 s. The deflate body was 3,473 transferred bytes and 19,083 decoded bytes. All 31 days complete after persistence in 0.317 s. This falls within the provisional single-request estimate of 1,395–4,100 bytes and 0.1–2.5 seconds. Enable automatic retrieval only for one contiguous gap on the explicitly opened cell in a single calendar month, including reference needs. Require confirmation for multiple requests or unknown cost. Controlled HTTP and Chromium checks passed for one month, repeat, broader scopes and non-triggering view changes. 69 focused cases passed.

### T18 · Recover an interrupted import

M · T16 batch lifecycle · R13–R15, AC11 · Durable journal,
restart reconciliation and recovery controls.

- [x] `T18` — Persist scope, source, progress, failure and retry state. Recover
  interrupted jobs as paused and offer explicit resume against current gaps.
  - [x] `T18-A` — Reconcile against published observations after interruption
    between a file replacement and journal update. Skip completed work,
    bound repeated failures and reject changed source or expanded scope.
    A cache clear cannot resurrect a job or trigger an automatic refill.
  - [x] `T18-V` — Exercise AC11 from a December-only copy using a controlled
    archive. If T17 is pending, seed its 31 days by explicit start for recovery
    tests and repeat the automatic path at CP4. Decline the remaining January work,
    then start explicitly. Browse, pause, interrupt, restart, resume and
    retry a failed batch. Compare unique keys, values, units, provenance
    and request logs against a clean run. Confirm December is unchanged.

**T18 evidence · December 23.** The controlled full-scale recovery test
passed in 25 min 31 s. After seeding 31 days, the approved January extension
covered 8,481,848 missing cell-days. A pause, worker reconstruction, three
simulated 503 failures and explicit resume produced exactly the same
successful request multiset as the uninterrupted import. Each copy had
16,963,758 unique cell and UTC date pairs across both months. Two-way
row differences were empty, including units and provenance. All original
December rows were preserved. The baseline directory timestamp was
unchanged. No bulk request went to Tuks.

The full run began at the T18 checkpoint. The final planner independently
reproduced its approved batches and verified zero remaining gaps. Focused
tests also cover a lost checkpoint after file replacement, retry counters,
changed source markers and cleared files. Chromium displayed pending work
without starting it and required explicit resume.

**CP4 · T15–T18**

- [x] `CP4` — With retrieval enabled repeat AC1, AC10–AC13 and the two
  independent outage paths. Show that the same cached search, changed
  weights and restored work never initiate weather traffic. Keep measured
  live costs separate from controlled recovery evidence.

**CP4 evidence · December 23.** All seven December checks passed on
`d961a7d` in 99.42 s with the pinned GeoNames inputs, including CLI
comparison, both AC13 tables, reweighting and a fresh app instance.
No weather requests escaped the offline transport. The separate positive
control detected its deliberate attempt. The two independent outage tests
and workspace restoration checks are recorded below.

## Final handoff

CP1–CP4 passed. See the [acceptance record](#acceptance-record) for the evidence behind each check.

- [x] `FINAL-1` — From a clean local build run `make quality` including the
  93% coverage floor and architecture rules. Run T02's UI checks and the
  CLI comparison from T01. Verify no new runtime service is required.
- [x] `FINAL-2` — Record evidence for AC1–AC15 on the served build, including
  real Mac launch and map, cache replay, controlled failures and measured P4.
  Distinguish automated, manual and live results. Document setup, startup,
  shutdown, storage, backup/restore, provider attribution and recovery in
  [README](../../README.md). Check a fresh setup against those instructions.
- [x] `FINAL-3` — Review the working tree for generated observations, personal
  records, credentials or build output. Document rollback by stopping the
  app, restoring the matching workspace backup if necessary and reopening
  the original compatible CLI dataset. Rebuild disposable indexes as needed.

### Local verification · December 23

- From an archive of code revision `d961a7d` with the updated README, used
  empty Python and browser dependency directories and the locked local
  package caches. `uv sync --locked --group dev --offline`, CLI version and
  help, `npm ci --offline`, `npm run format:check`, `npm run typecheck`,
  `npm test` (two tests), `npm run build` and `npm run e2e` (eight Chromium
  tests) passed. `make quality` passed 201 tests, 95.99% coverage against a
  93% floor and five import contracts. No files needed formatting.
- A separate clean launch with the pinned GeoNames directory, an empty
  workspace and no weather reported 30,401 cells, no ranks and all 279
  Sanremo dates missing. The queue stayed idle. Control-C exited cleanly.
  This complements the Safari launch and live map checks in T02 and T12.
- All 20 full-catalogue Chromium tests passed against the Python-served
  production UI at `f854db8`. A separate earlier run with the restricted
  catalogue passed 19 tests. The eight-test isolated suite replaces weather
  at the HTTP transport and exercises the real browser, job worker and
  cache. It saw three failed attempts, a successful explicit retry and
  reuse of the published 31 days by the second town. Simulated tiles kept
  the map usable. The delayed-response test also covers reopening after
  a completed job. Saving new defaults leaves the active search intact.
- The production build reports a large JavaScript chunk and Lucide client
  directive warnings. npm reported an unapproved optional `fsevents` install
  script. No extra install scripts were enabled. The built UI and map
  worker ran successfully. Cold full-catalogue queries can take seconds.
  During concurrent recovery the December API took 15.32 s cold and 12 ms
  warm. See T03 for the initial measurements.
- Reviewed changed paths and checked the diff for whitespace, private keys,
  credential patterns, personal databases, observations and generated UI
  output. Only source, locked dependencies, tests, configuration and
  documentation belong in the change.
- For rollback stop the app and any CLI writer, restore the matching
  workspace backup if needed and reopen the compatible CLI dataset.
  Cached search indexes live in memory. See [backup and rollback](../../README.md#backup-and-rollback)
  for data paths and the separate weather reset procedure.

### Acceptance record

The table distinguishes checks of the running browser app from controlled
data cases in the [Python suite](../../tests/unit/). The [browser suite](../../web/e2e/)
runs against assets served by Python. The [December replay](../../tests/replay_december.py)
checks the CLI and the API with archive traffic trapped at the transport.
The [January rehearsal](../../tests/recover_january.py) substitutes decoded
observations before publishing real Parquet files in temporary copies.

| Check | Evidence |
| --- | --- |
| AC1 | Safari cold launch, stop and relaunch. Live Chromium map requests and visible attribution. Isolated browser tests block each service separately and retry it. |
| AC2 | GeoNames input hashes and all 78,639 ID, cell and status combinations matched. Fixture cases cover duplicate names, islands and a retained cross-border cell. Chromium changes defaults separately from applied geography. |
| AC3 | Calendar and API fixtures check both windows, winter, recurring boundaries, leap days and no complete stay. Chromium previews and applies UTC dates. |
| AC4 | Daily fixtures check exact sunshine, high and rain boundaries, same-day conjunctions and independent missing inputs. Browser editor adds a fourth condition. |
| AC5 | Controlled series checks all statistics, tied years, p90 of 4.2 and partial coverage. Browser shows 4/9, annual values and population deviation. |
| AC6 | The cross-year fixture yields two gloomy days continuously and one per month. Missing sunshine removes that occurrence. Zero daylight retains the run. |
| AC7 | Controlled scoring tests check mandatory precedence, weight reversal, tied ranks and unknown preferences. Browser shows near misses and rule contributions. |
| AC8 | Browser tests exercise automatic and forced layers, explicit bounds, Sanremo and Seborga. Controlled verification conflicts withhold only the affected town. |
| AC9 | Controlled list, detail, map and rule comparisons return −15 mm, then +15 mm with swapped roles. Losing the reference preserves the absolute 40 mm. |
| AC10 | Original CLI export agrees on 60,802 window and cell keys. Both windows have 30,284 ranked cells and 117 gaps. Reweighting and restarting cause zero weather attempts. |
| AC11 | T17 records the single live sample. Browser tests cover decline, pause on relaunch and a complete HTTP retry through the simulated archive. T18 records the full recovery comparison separately. |
| AC12 | Chromium saves, restores and edits personal work across changed defaults and mixed comparison methods. Isolated storage tests clear weather, reload saved records and check removal. |
| AC13 | Real study totals agree for both windows and methods, including all 2,148 towns sharing first rank under the nine-year means rule. Browser restores the 5,909 eligible towns. |
| AC14 | Matched-year fixtures switch each comparison independently and check gaps, strict equality and unknown mandatory evidence. Chromium changes reference and inspects paired wins. |
| AC15 | Controlled list and map tests compare 100/0 with 75/75 and retain both tied months. Partial and alternating failures are tested independently. Chromium restores the unresolved January tie and the December winner. |
