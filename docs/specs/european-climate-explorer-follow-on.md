# European Climate Explorer follow-on proposal

**SUNWARD-SPEC-002 · Draft · 2026-12-16**

Extend the [accepted pilot](european-climate-explorer-spec.md) to historical
comparisons against Sanremo and discovery in selected areas. Add towns,
native cells and dates [on demand](../../README.md#import-and-compare-ecmwf-ifs-from-2017)
using the same Tuks endpoint, dataset and archive revision. For newer IFS
files, the operator can [refresh the Ubuntu archive](../../DEPLOY.md#refresh-the-archive)
first. Defer a Europe-wide weather scan.

## Follow-on status

As of 2026-12-24, comparisons use IFS. The [earlier ERA5 and full-grid
checks](#era5-verification-limits) are historical and impose no prerequisites.

- **X1 · Prague.** The [sample](../../examples/ifs-europe-sample.csv)
  includes Prague (GeoNames `3067696`) and Sanremo (`3167777`).
  `compare-history --reference-id` and the [interactive MVP](interactive-climate-explorer-mvp-spec.md#explore-and-compare)
  support one selected reference. Verification of each town as the
  reference in the report and export remains open. Simultaneous references
  are proposed in [C, R8](interactive-climate-explorer-full-spec.md#compare-and-investigate).
- **X2 · Reliability.** The [December replay](#december-reliability-x2)
  verified both historical windows. [CLI tests](../../tests/unit/test_history_cli.py)
  cover calendar boundaries.
- **X3 · SARAH-3 and station checks.** Before comparing sources, define
  compatible variables, dates, locations, station selection and usage
  rights. Compare coverage and disagreement over the overlap and record
  how well each sample represents the town. See [C, R6–R7](interactive-climate-explorer-full-spec.md#broader-evidence).
- **X4 · Interactive map.** The [MVP passed acceptance](interactive-climate-explorer-mvp-spec.md#acceptance-record).
  The [full explorer](interactive-climate-explorer-full-spec.md) remains a draft.

## Historical comparison

Use only the ECMWF IFS 9 km operational archive from January 1, 2017
for European historical comparisons. Start with Nice, Sanremo and Genoa.
Add towns on demand. Retain UTC days and existing thresholds.

- **Windows.** Compare 2017–2025 and 2021–2025 through December 31, 2025.
  The first possible 10-year window ends December 31, 2026, once the full
  year is available.
- **Periods.** Report January through December separately. Include a
  December–February winter only if it fits entirely inside the window.
  Label it by January year. The initial windows allow eight and four
  winters. December 2025 still counts in the monthly summary.
- **Interpretation.** ECMWF changes the operational model between cycles.
  Results describe archived estimates for each period. See [ECMWF model changes](https://www.ecmwf.int/en/forecasts/documentation-and-support/changes-ecmwf-model)
  and the [Open-Meteo IFS archive](https://open-meteo.com/en/docs/historical-weather-api#data_sources).

Apply predicates daily. Per metric and window, weight complete months or
winters equally. Average period totals for day counts and sunshine hours,
and period means for daily temperatures. Each complete February contributes
one sunny-day total, including February 29 when present.

Show valid and expected days and eligible and expected periods per metric,
including Sanremo on the same basis. Show a partial estimate if at least
one period qualifies and mark the metric unavailable if none do. Rank only
when every expected period qualifies for the selected metric.

Derive IFS temperature extrema from 24 verifiable hourly readings per UTC
day throughout the study. A missing or ambiguous hour invalidates only that
day's extrema. Keep daily mean temperature, sunshine, daylight and
precipitation from the same API response.

### Command and export

Use `sunward import SHORTLIST --model ecmwf_ifs` with a separate dataset.
A fresh IFS town dataset records its endpoint and any supplied
`--archive-revision`. Keep both when resuming or adding towns or dates.
Legacy caches with one recorded endpoint can resume from that endpoint.

Run `sunward compare-history SHORTLIST --end-year 2025 --window-years 9
--window-years 5 --dataset ifs-europe-2017-2025 --csv PATH`. Reuse the
cache, ranking and threshold flags. Keep the single-period command.

- **Console.** Show the ranking metric for each month and winter. Mark
  Sanremo when shortlisted.
- **CSV.** Write one row per location, window, month or season type and
  metric. Include value, valid and expected days across all candidate
  periods, eligible and expected periods, coverage status, model, source
  URLs, archive revision, returned cells, shortlist coordinates, thresholds
  and reference identity. Give rank or exclusion for the selected metric
  within each window and period type. A one-year window has no complete
  cross-year winter. Report winter unavailable.
- **Coverage.** For each window and period type, count missing dates,
  returned dates with missing inputs and measured zero-daylight dates
  across all expected periods. Zero daylight leaves sunshine fraction
  undefined and can exclude a period from fraction-based rankings.
  Usable sunshine still counts toward hours and gloomy days.

### Year-to-year reliability

The December 2026 follow-up requests X2 for the cached December study.

- **X2-R1** For one month or winter, show complete annual period totals
  for the ranking metric, minimum and all tied years, median and population
  standard deviation. Keep mean, coverage and rank rules. Label winters
  by January year.
- **X2-R2** Report the longest run of consecutive UTC days below the gloomy
  threshold (default one sunshine hour) per complete sunshine period and
  the maximum across periods. Reset at period boundaries. Runs can cross
  New Year within a winter. A missing date or sunshine value excludes the
  period. Zero daylight with recorded sunshine still permits measurement.
- **X2-R3** Show both sample sizes. One complete period gives zero spread.
  Leave unavailable statistics blank in CSV. Include reference, thresholds
  and archive metadata for offline reuse.

**X2-AC1** Check known totals, tied worst years, even and odd medians,
single-period spread and a fully missing location in both console and CSV.

**X2-AC2** Test a date gap, missing inputs, zero daylight, exact threshold
and a December–January gloomy run. Check month and winter boundaries and
independent coverage.

**X2-AC3** Replay the filtered European December cache offline. Reconcile
means with the historical export and compare both windows to Sanremo.

### December reliability (X2)

Exclude France and Spain, including islands, before selecting cells.
Keep cross-border cells used by eligible towns. The study covers 77,099
towns in 30,401 IFS cells and 8,481,879 daily observations for 2017–2025.
Run the [offline comparison](../../README.md#compare-year-to-year-reliability-offline)
using the [X2 rules](#year-to-year-reliability).

On 2026-12-22 both windows reproduced pleasant-day means and coverage
across 60,802 results. An independent daily recount confirmed annual counts
and longest gloomy spells. Each window ranked 30,284 cells by pleasant
days. Zero daylight excluded 117. All 30,401 had complete sunshine data
for gloomy spells.

## Archive feasibility

The selected Open-Meteo API model is `ecmwf_ifs`. The Tuks image at
`7baab4b1dcc61889a48df6052d2818ffb66e2de0` maps that request and the
`data/ecmwf_ifs/` sync domain to the native O1280 grid. On 2026-12-16
the hosted API returned all 24 hourly temperatures for Sanremo, Nice and
Genoa on both January 1 and 2, 2017, and on February 29, 2020. Daily
extrema were empty on those dates. On December 31, 2025, the hosted
daily extrema differed from the hourly-observation method for Nice and
Genoa. Tuks returned calculated daylight only for IFS on all four dates.
[Pinned IFS grid and storage](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/EcmwfEcpds/EcmwfEcpdsDomain.swift)

The public S3 inventory has `temperature_2m`, `precipitation` and
`direct_radiation` annual files for 2017–2022, 21-day chunks spanning
the requested range, and `static/HSURF.om`, `static/soil_type.om` and
`static/meta.json`. Replaying the pinned date selection against the
captured object listing produced 183 objects totaling 753.15 GB for
2017–2025. Including 2026 produced 237 objects totaling 836.09 GB
(778.7 GiB), which matches the operator's `237 files (778.7 GB)` line.
The three 2017 annual file headers and a 2022–2023 boundary chunk
confirmed the O1280 layout with 6,599,680 locations and chunks of six
locations by 504 hours. The regional box contains 407,191 centres
and selects 68,497 of 1,099,947 spatial blocks, matching both radiation
objects in the operator's log. For those two objects, transferred bytes
less merged gaps were about 14 and 23 in the displayed MB units, including
metadata reads. Compressed block sizes vary by variable and date. The
largest source object in the captured selection was 36.23 GB before cropping.
The IFS refresh checks the historical files and recreates the API with a
read-only mount of the downloaded archive. Record size on the reported
100 GB filesystem and verify the resulting API responses on Ubuntu.
[IFS deployment runbook](../../DEPLOY.md#refresh-the-archive) ·
[Open-Meteo public data](https://github.com/open-meteo/open-data) ·
[Pinned regional block selection](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/SyncBoundingBox.swift)

### Self-hosted IFS acceptance

On 2026-12-17, Tuks returned all six fields with expected units and UTC
dates for January 1–2, 2017, December 31, 2017 through January 1, 2018,
January 15, 2019, February 29, 2020, December 31, 2025 and December 15,
2026. Revision `tuks-ifs-observed-2026-12-17` identifies this observation.
See the deployment runbook for host mount and disk checks.

- **Shortlist.** The three-town 2017–2025 import yielded 9,861 complete,
  unique daily rows. Two offline runs produced identical console and CSV
  exports with 780 report rows.
- **Regional bounds.** Santa Cruz das Flores, Perm, Longyearbyen and Las
  Palmas de Gran Canaria sampled all four sides. Each returned six fields
  on January 1, 2017, February 29, 2024 and December 15, 2026. Four native
  centres well beyond the western, eastern, northern and southern bounds
  returned only calculated daylight on those dates.
- **Source differences.** Hosted and Tuks shortlists agreed throughout on
  cells, daylight, temperature and precipitation. Sunshine differed on
  8,999 of 9,861 days, changing 57 sunny-day classifications and eight of
  78 monthly and winter ranks. On Genoa's largest-difference day, December
  22, 2023, hourly direct radiation matched. Derived direct normal irradiance
  and sunshine duration differed. This spot check establishes a difference
  in derived values. Keep endpoint and revision fixed throughout each
  comparison and town verification.
- **Controlled checks.** IFS tests rejected a second source even for
  disjoint dates, recovered transient failures and retried exhausted tiles
  on resume. The CLI kept progress on stderr and JSON on stdout. A local
  rehearsal with stored daily values and synthetic hourly temperatures
  reproduced the 780 rows. The live checks used Tuks observations.

## Earlier ERA5 feasibility evidence

The earlier ERA5 source was the published `s3://openmeteo` hourly
`data/copernicus_era5/` inventory with the pilot's pinned Open-Meteo 1.9.0
amd64 image, digest
`sha256:b0834b10ae23544af72de6c7f296e86b37afd6b0906ca51523e0ba1da06d7fa3`,
source revision `7baab4b1dcc61889a48df6052d2818ffb66e2de0`.
Checked on 2026-12-16 using S3 ListObjectsV2 sizes and keys under
`temperature_2m/`, `precipitation/`, `direct_radiation/` and `static/`.
The 2025 script enumerates just the pilot chunks. The pinned reader looks
for yearly files and then reads chunks for the remaining dates.
[Open-Meteo Open Data](https://github.com/open-meteo/open-data) ·
[Pinned archive reader](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/OmFileSplitter.swift) ·
[Live ERA5 pilot evidence](european-climate-explorer-spec.md#live-archive-verification)

| Daily fields | Inputs at the pinned revision |
| --- | --- |
| Mean, minimum and maximum temperature | Hourly `temperature_2m`. Mean uses 00:00–23:00 UTC. The extrema aggregate the per-hour Hermite extrema, which need temperature from 23:00 UTC the preceding day through 01:00 UTC the following day. |
| Precipitation sum | Sum hourly `precipitation` for 00:00–23:00 UTC under the pilot convention. |
| Sunshine duration | Sum the hourly sunshine duration derived from `direct_radiation` and solar geometry at the returned grid coordinates. |
| Daylight duration | Calculate from date and grid latitude. This field needs no daily radiation file. |

[Pinned daily aggregation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/GenericDailyCalculator.swift) ·
[Hermite read window](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/HermiteIntervalExtrema.swift#L50-L58) ·
[Sunshine derivation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/VariableHourly.swift#L1680-L1688) ·
[Daylight calculation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/ForecastapiController.swift#L632-L637)

All three variable prefixes have annual files through 2021. Select the
requested annual files through 2021 and also the preceding annual temperature
file. For all three windows, the post-2021 inventory is contiguous from
chunk 904 through 973, with temperature also in 974. The 504-hour chunk 904
starts December 23, 2021 and covers the start of 2022. Chunk 974 begins at
00:00 UTC on January 1, 2026. Include the four listed static files
(`HSURF.om`, `HSURF_safe_copy.om`, `soil_type.om`, `meta.json`), totaling
844,987 bytes. A study window can therefore share the same historical
endpoint and archive with the other windows.

| Standalone archive | Byte total | One copy or transfer | One copy plus existing pilot | Two copies plus existing pilot |
| --- | ---: | ---: | ---: | ---: |
| 2006–2025 | 218,124,848,171 | 203.14 GiB | 213.78 GiB | 416.92 GiB |
| 2016–2025 | 111,794,432,907 | 104.12 GiB | 114.75 GiB | 218.87 GiB |
| 2021–2025 | 58,589,004,099 | 54.57 GiB | 65.20 GiB | 119.77 GiB |

Totals include boundary temperature objects and static files. Allow extra
space for container layers, filesystem overhead and transient files.

- Same-filesystem promotion by rename needs one historical copy plus the
  retained 2025 archive (about 10.64 GiB).
- Copying to another serving filesystem needs a full copy on each during
  transfer. A separate refresh also needs two historical copies.
- Even serial whole-file sync may need space for one incoming object
  alongside its old copy. Keep the 2025 configuration and archive together
  for rollback.

**Initial archive** · The operator reported 100 GB free and chose ten
years of European data. The plan called for a separate staging
directory, regional box `27,-32,82,60` for sample and full run, and a
read-only serving mount in a separate Compose project.

Regional sync keeps the original grid and copies whole compressed blocks
for selected cells. Unsupported layouts can require whole objects. Measure
transfer and peak staging space for annual and chunk files before estimating
the regional run. If grid, coverage or reproducibility checks fail and the
window fits, use global files. A compatible operator-supplied archive can use
the same diagnostics.

[Pinned sync options and fallback](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Commands/SyncCommand.swift) ·
[Pinned regional block selection](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/SyncBoundingBox.swift)

### Compatibility sample

Use the static files above and the relative variable paths in this table
for the initial 10-year archive. If all files fall back to whole objects,
the sample requires about 26 GiB. Measure the regional equivalent. A
different start year changes the first-date row to that year for all three
fields and the previous year for temperature.

| Sanremo diagnostic dates in UTC | All three variables | Extra temperature only |
| --- | --- | --- |
| 2016-01-01 | `year_2016.om` | `year_2015.om` |
| 2021-12-31 through 2022-01-01 | `year_2021.om`, `chunk_904.om` | |
| 2024-02-29 | `chunk_942.om` | `chunk_941.om` |
| 2025-12-31 | `chunk_973.om` | `chunk_974.om` |

The sample specified an explicit allowlist within the `--year 2015-2026`
filter. The [historical run](#historical-era5-shortlist) checked the
endpoint. Regional transfer bytes, peak staging space and available
space on the archive filesystem remained unverified.

### Historical ERA5 shortlist

On 2026-12-16 the owner chose a ten-year European archive first, with
five-, ten- and twenty-year windows ending in 2025. The twenty-year
extension was deferred. The Tuks checkout at `8e6edb8` configured the
pinned image above. Sanremo returned all six fields with the expected
units and UTC dates for the compatibility sample and 2019-01-15.
The December 2026 freshness probe found complete data for December 1–9
and incomplete coverage for December 10–16.

Yearly imports from `https://meteo.tuks.cz/v1/archive` populated
`era5-europe-2016-2025`. Controlled overlapping and single imports
agreed across 62 dates spanning New Year and leap day.

The Sanremo 2016 request wrote 366 fully covered days in 0.855 s and
14,341 Parquet bytes. The overlapping 2016-12-25 through 2017-01-03
request returned all 10 dates in 0.281 s. The ten calendar-year imports
for all three cities took 25.11 s in total. The resulting 241,173 bytes
of Parquet contain 10,959 unique location/date keys, 3,653 per location,
with all six fields finite and expected units on every row. The three
stable returned cells were Sanremo `43.75,7.75`, Nice `43.75,7.25`
and Genoa `44.50,9.00`.

The 2025 pilot replay matched all 30 December metrics, coverage counts
and sunny-day ranks. Controlled comparisons included a partial season,
a cross-year winter and tied ranks.

Two offline runs on the verified 2016–2025 cache produced byte-identical
console and CSV output. An independent daily Parquet count confirmed all
78 sunny-day averages across 780 data rows. Each applicable monthly metric
had 10 or 5 complete months. Winters follow the January-year convention.

| Window | Complete winters | Sanremo mean sunny days | Nice mean sunny days | Genoa mean sunny days |
| --- | ---: | ---: | ---: | ---: |
| 10-year | 9 | 74 | 73 | 56.67 |
| 5-year | 4 | 74.5 | 75.25 | 57.5 |

After adding missing-date, missing-input and zero-daylight counts, replay
matched all 780 rows on the original columns. Expanded CSV SHA-256
`77409e004634a2155662bb5e4ae9056caf5562f18047d7fc802f09595f9b79c5`.

### ERA5 verification limits

These checks were retired on 2026-12-24 after the switch to IFS.
The earlier results cover specific samples and local fixtures.

- **H1A, H1A-V1.** Local fixtures covered the 22-file sample, 234-file
  inventory, interrupted staging and equivalent reruns. Direct checks of
  the installed ERA5 size, mount and host inventory remained outstanding.
- **G1, G1-AC1, G1-V1.** The [coastal](#full-year-tile-benchmark) and
  [European](#representative-european-sample) samples tested agreement
  between town and cell requests. A full scan still needed agreed bounds,
  island and coastal eligibility, matching tolerances and a resource budget.
- **G2, G2-V1.** A 21-cell fixture recovered an interrupted second batch
  without duplicate dates. A complete live scan with coverage, rankings,
  failed tiles and resource measurements was never verified.
- **G3, G3-V1, GC1-V1.** The [bounded shortlist](#era5-grid-and-town-results)
  replayed offline. Final selection rules and an end-to-end check of the
  full region remained open.

## Discovery feasibility

Use cell IDs of the form `ecmwf_ifs:o1280:<row>:<column>`, with rows
numbered north to south and each row's columns starting at longitude
0° and increasing eastward. The number of columns varies by row.
The [native grid implementation](../../src/sunward/features/climate/grid.py)
uses the pinned Open-Meteo nearest-cell calculation and compares returned
centres at the API's Float precision. The Sanremo reference is
`ecmwf_ifs:o1280:656:57`. [Pinned Gaussian grid](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Domains/GaussianGrid.swift)

The dated GeoNames snapshot below produced these IFS candidate counts.
The Python mapping agreed with the pinned Swift implementation at all
99,896 in-bounds town coordinates in the first scope. Four towns
resolved to centres outside the half-open regional bounds and were
excluded. The maximum in-bounds matching distance was 8.677 km.

| Candidate scope | Matched towns | Distinct IFS cells | Shared cells | 2017–2025 grid requests |
| --- | ---: | ---: | ---: | ---: |
| GeoNames Europe within the archive bounds | 99,892 | 39,161 | 20,819 | 17,631 |
| Same scope with Türkiye added within the bounds | 104,242 | 41,973 | 21,635 | 18,891 |

Adding Türkiye as a country adds 4,350 towns, 2,812 distinct cells and
1,260 annual batch requests across the nine-year scan. Two native cells
are shared between towns in that addition and the GeoNames Europe scope.
With the same snapshot and regional bounds, the 9 km and 25 km cutoffs
produce identical European candidate and evidence files.

| Distance cutoff | GeoNames Europe towns | Distinct IFS cells | 2017–2025 grid requests |
| --- | ---: | ---: | ---: |
| 5 km | 79,539 | 35,012 | 15,759 |
| 8 km | 99,849 | 39,131 | 17,613 |
| 9 km or 25 km | 99,892 | 39,161 | 17,631 |

The four excluded towns have GeoNames IDs `474821`, `496275`, `520473`
and `569295`. In each case the town lies west of 60° E and the nearest
IFS centre lies exactly on the excluded eastern edge of the archive.

The [bounded IFS workflow](../../README.md#import-a-bounded-ifs-tile)
uses the same 24-hour temperature method for towns and cells. Grid resume
uses the stored revision. Verification records the actual source for the
selected dates and uses the grid revision label. Record source or revision
mismatches in evidence before withholding affected towns.

Offline fixtures rejected unexpected cells, skipped complete batches on
rerun and preserved distinct towns sharing a cell. Replaying captured
hourly temperatures for the three pilot towns reproduced all six stored
fields on January 1–2, 2017, February 29, 2020 and December 31, 2025.

The [Ligurian probe](../../scripts/probe_ligurian_tile.py) tests one
20-cell IFS request (O1280 rows 655–658, columns 55–59). It compares
daily values and units with three individual centres and towns resolving
inside the tile. Predictions place Sanremo and Seborga together,
Ospedaletti in a neighbouring cell and Genoa outside. It records predicted and returned
IDs, compressed body size when applicable, decoded JSON and CSV sizes,
batch time and peak client memory.

For the [representative IFS shortlist](../../examples/ifs-europe-sample.csv),
run the probe with `--towns` to verify live matches and export native
centres for import and ranking replay. The 20 towns from the dated
[GeoNames snapshot](#candidate-town-coverage) span Atlantic islands,
northern and inland Europe and the Mediterranean. Sanremo and Seborga
share one of 19 predicted cells. A full 2017 sample expects 6,935 cell-days.
Fixtures verify that an unexpected cell names the town and fails the command.

**Hosted Open-Meteo IFS results**

| Sample | Coverage and matches | Transfer and time |
| --- | --- | --- |
| January 1–2, 2017, tested 2026-12-16 | All 38 cell-days and 20 predictions. Six fields and units matched for every town and three individual centres. Longyearbyen and Tromsø had zero daylight and sunshine both days. | 3,573 response bytes in 2.69 s |
| Full 2017 | All 6,935 cell-days and the same 20 matches. | 679,245 bytes in 2.92 s, 4,245,323 decoded JSON bytes. Full probe 9.21 s at about 83 MiB peak client memory. |

Replaying the short capture through `import-grid` wrote 38 rows. Annual
replay wrote 281,550 Parquet bytes. Both skipped all 19 cells on resume
and reproduced identical offline reports twice. The annual console and
ranking CSV covered 2,470 rows. All 130 Sanremo metrics matched the
hosted shortlist on value, coverage and native cell. Measure the same
annual sample on Tuks before estimating production load.

Through 2025 the sample yielded 62,453 unique cell-days with all six
fields. Two offline runs produced identical 4,940-row reports. All 260
Sanremo metrics matched the separate hosted shortlist. Nine- and five-year
windows contained eight and four complete winters (722 and 361 days per
cell). After HTTP 429 on the initial run, pauses between annual requests
allowed completion in the same cache. These trials were subject to [Open-Meteo request limits](https://open-meteo.com/en/pricing).

### Self-hosted IFS discovery

On 2026-12-17 the two annual Tuks probes returned complete data for
all cells and matched all tested towns to their predicted centres.
Three individual native-centre requests per sample agreed with their
batch results on all six fields.

| 2017 sample | Cell-days | Batch response bytes transferred | Batch time | Probe time |
| --- | ---: | ---: | ---: | ---: |
| 20 Ligurian cells | 7,300 | 705,422 | 1.21 s | 2.19 s |
| 19 representative European cells | 6,935 | 677,934 | 1.94 s | 5.54 s |

Both captures imported and resumed locally with complete coverage.
Reruns reproduced identical offline rankings. All 130 Sanremo metrics per
sample matched the Tuks town shortlist.

- **December 2017, European sample.** Athens and Valletta tied first with
  27 sunny days. A rank-6 cutoff kept seven verified towns and all 217
  daily observations. Sanremo and Seborga shared a cell, rank 6 and 23
  sunny days. Offline shortlist and evidence exports repeated byte-for-byte.
- **Through 2025.** The same 19 cells yielded 62,453 unique cell-days with
  all six fields. Two offline runs produced identical 4,940-row reports.
  All 260 Sanremo metrics matched the separate Tuks shortlist. Nine- and
  five-year sunshine-hour reports covered 722 and 361 winter days per cell.
  A cached 2025 rerun skipped all 19 cells without writes or requests.
- **December, rank 5 cutoff.** Seven towns were verified over nine
  years and six over five. Athens tied the shared Sanremo and Seborga cell at
  rank 5 over nine years and ranked sixth over five. All 217 December 2025
  town-days matched native cells on all six fields. Both windows reproduced
  shortlist and evidence exports byte-for-byte.

At the European sample rate, 17,631 serial batches would transfer about
12 GB and spend about 9.5 hours in HTTP requests. Eight further annual
imports of one tile took 2.85–4.17 s each (mean 3.51 s including client
processing and writes). Scaling that mean gives about 17 hours. Neither
extrapolation measures full-run time or Ubuntu load.

### Discovery traffic estimate

Filtering the dated GeoNames Europe inputs by country code (`FR`, `ES`)
leaves 77,099 towns in 30,401 IFS cells, saving 8,760 cells and 3,942
requests over 2017–2025. The estimates use the two measured Tuks annual
response sizes per cell-day and serial batches of up to 20 cells. They
cover response bodies for an empty cache, before retries, request
overhead, or individual town verification.
[Tuks measurements](#self-hosted-ifs-discovery)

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

### Local discovery capacity

These earlier Mac trials used GeoNames Europe within archive bounds before
French and Spanish exclusions. Nine-year request counts assume up to 20
cells per request before retries.

**Synthetic cache.** The 39,161 cells held 128,722,207 daily rows in
3.12 GB of Parquet. A 2025 resume scan found all completed cells in 3.46 s.

| Operation | Elapsed | Peak process memory | Output |
| --- | ---: | ---: | --- |
| Rank nine- and five-year windows | 157 s | 3.15 GiB | 10,181,860 rows in a 4.09 GB CSV |
| Join December towns offline | 35 s | 270 MiB | One evidence row per town |

On that 39,161-file cache, three 2025 resume scans each found every
completed cell. Scanning 512 files at a time cut peak memory from 1,949
to 194 MiB and raised median time from 2.87 to 4.14 s. A separate CLI
replay confirmed all 39,161 cells for each of nine years in 45.24 s at
220 MiB peak, without HTTP requests or writes.

**Local imports.** A local HTTP fixture replayed captured IFS weather
with substituted coordinates and dates. These trials isolate the client
and storage from network and Ubuntu service work.

- **500 cells.** `import-grid` wrote year one in 8.90 s and appended year
  two in 9.79 s. Cached rerun took 0.05 s without requests or writes.
  The cache held 365,000 unique complete cell-days in 12.05 MB. Peak client
  memory across stages was 375 MiB.
- **39,161 cells, 2017.** The importer processed 1,959 tiles and wrote
  14,293,765 unique complete cell-days in 712 s. Cache size was 585 MB,
  final JSON 34.7 MB and fixture peak memory 564 MiB. Resume confirmed
  complete coverage in 3.61 s without requests or writes.
- **500 cells, 2025.** Writing 182,500 rows took 8.98 s cold and 10.82 s
  after eight cached years. The latter cache held 1,643,500 unique cell-days.
  Row comparison confirmed intact earlier years and identical new rows.

Measure self-hosted request time and load before setting a full-run budget.

### Earlier ERA5 approach

The candidate path batches exact native-grid coordinates through the same
pinned archive API as the shortlist. Use a grid ID with the archive domain
and integer row and column of the 0.25° WGS84 grid starting at 90° S,
180° W. Require returned coordinates to match that centre. Send UTC,
`models=era5`, `cell_selection=nearest` for explicit cells, and one
`elevation=nan` per coordinate. This keeps the API's derivations for
sunshine and daylight and its numeric precision. A separate direct hourly
reader would need to reproduce the pinned aggregation and pass a new parity
check before replacing this path.
[ERA5 grid](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Era5/Era5Domain.swift#L136-L147) ·
[Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

### Observed Ligurian sample

On 2026-12-16, one Tuks archive request covered all 20 cells from latitude
43.50° to 44.25° and longitude 7.25° to 8.25°, both inclusive in 0.25°
steps, for December 29–31, 2025. It returned 60 complete cell-days.
Three individual requests with the shortlist query settings, on centres
`43.50,7.75`, `43.75,7.75` and `44.25,7.75`, matched the batched result
exactly for all six fields, units and dates. The same six fields also
matched for the tested towns after joining on their returned cells.

| Town input | Requested latitude, longitude | Returned latitude, longitude |
| --- | --- | --- |
| Sanremo | 43.81725, 7.77720 | 43.75, 7.75 |
| Ospedaletti | 43.80221, 7.71830 | 43.75, 7.75 |
| Dolceacqua | 43.849754, 7.623731 | 43.75, 7.50 |

The single batch response was 13,394 bytes and its 60-row CSV was 3,599
bytes. Across the batch, three single-cell requests and one town request,
the response bodies totaled 17,346 bytes. The probe wrote 20,945 logical
bytes and the output directory occupied 36 KiB on disk. The local probe took 1.50 s
elapsed including network and CSV work, with 29.3 MiB peak process RSS.
These are client observations for a single three-day sample. Server resource
use, historical performance and the limit for a full run still need a
representative tile on the historical archive.
[GeoNames Ospedaletti](https://www.geonames.org/3171839) ·
[GeoNames Dolceacqua coordinates](https://www.geonames.org/search.html?country=IT&q=Ligurien&startRow=50) ·
[Pilot Sanremo coordinates](../../examples/pilot.csv)

The table records the earlier Tuks ERA5 result at the API's returned
precision. For a spot check against an ERA5 archive, query the same
centres with the batched and individual settings below.

| Cell | UTC date | Sunshine s | Daylight s | Mean °C | Min °C | Max °C | Precipitation mm |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 43.75, 7.75 | 2025-12-31 | 31669.63 | 32315.94 | 8.9 | 8.1 | 9.9 | 0.00 |
| 44.25, 7.75 | 2025-12-31 | 30928.80 | 32107.20 | -1.8 | -4.5 | 1.8 | 0.20 |

```sh
daily=sunshine_duration,daylight_duration,temperature_2m_mean,temperature_2m_min,temperature_2m_max,precipitation_sum
curl -fsSG https://archive-api.open-meteo.com/v1/archive \
  --data-urlencode 'latitude=43.75,44.25' --data-urlencode 'longitude=7.75,7.75' \
  --data-urlencode 'elevation=nan,nan' --data 'cell_selection=nearest' \
  --data 'start_date=2025-12-31' --data 'end_date=2025-12-31' \
  --data 'models=era5' --data 'timezone=UTC' --data-urlencode "daily=$daily"
```

For each shortlist query, send one coordinate pair, one `elevation=nan`,
and omit `cell_selection`. Compare the six field arrays and their units.

### Full-year tile benchmark

The [tile probe](../../scripts/probe_ligurian_tile.py) uses the
same response decoder as the shortlist client. It checks all six daily
fields, dates, units and returned coordinates for the 20 cells. It compares
three native centres and the towns that resolve within the tile against
individual shortlist requests, and reports towns outside the tile.

```sh
OPEN_METEO_BASE_URL=https://archive-api.open-meteo.com uv run python \
  scripts/probe_ligurian_tile.py \
  --model era5 --start 2025-01-01 --end 2025-12-31 --output .tmp/liguria-2025
```

The Tuks run on 2026-12-16 returned all 7,300 cell-days. The three
native centres and the two in-tile towns matched exactly. Sanremo and
Ospedaletti shared `43.75,7.75`. Genoa resolved to `44.50,9.00`, outside the
tile. The tile response was 377,756 bytes and the CSV was 424,355 bytes.
The output directory occupied 788 KiB. The client took 1.34 s wall time
including the individual checks and writes, with 49.2 MiB peak RSS.
Use a new output directory per run. Once the historical archive is
available, point the probe at that endpoint and repeat for a historical
year to measure it separately.

On 2026-12-16, the 2016 Tuks run returned all 7,320 cell-days with
the same three exact native-cell checks, shared town cell and out-of-tile
Genoa match. The response was 378,326 bytes, the CSV was 425,028 bytes,
and the client took 0.96 s with 48.8 MiB peak RSS. The same 20-cell grid
then imported all 73,060 unique cell-days over 2016–2025. All six fields
were present per day and the compressed local cache was 1,608,128 bytes.

The rectangular staging envelope contains at most 81,549 native centres
(221 latitudes × 369 longitudes), including sea cells. This is roughly
298 million cell-days over 2016–2025. At the observed bytes per cell-day,
an unfiltered run of that rectangle would transfer about 15.4 GB of tile
responses and write about 17.3 GB of CSV if all such outputs were retained.
These are sizing estimates for the unfiltered rectangle. The agreed
eligible cell count, compressed cache footprint, Ubuntu service load
and elapsed full-run budget still need evidence.

### ERA5 grid and town results

All 260 Sanremo metric rows in the Ligurian grid matched the historical
town report on values and coverage. A 2025 rerun skipped all 20 cells.
Batching writes per location cut median local replay time for 7,320
observations from 9.40 s to 0.28 s. The live decade import fell from
104.59 s to 11.12 s with byte-identical Parquet for all 20 cells.

The bounded Tuks run verified distinct GeoNames IDs for Sanremo and
Ospedaletti, each with 31/31 December 2025 days at the predicted cell
`copernicus_era5:535:751`. The two towns shared rank 7 with 24.4 sunny
days per December over 2016–2025 in the 20-cell ranking. Genoa was
outside the tile and the export recorded its cell as unranked. Both rounds
of offline verification produced byte-identical town and evidence CSVs.

In the synthetic 1,000-cell trial, aggregating periods in DuckDB and
reading 512 cells at a time reduced peak memory from 701 to 370 MiB and
runtime from 5.02 to 3.72 s with identical reports.

The revised ranking also completed a local synthetic run on the 12,645
GeoNames Europe candidate cells. It processed 46,192,185 daily rows from
445 MB of Parquet in 45.4 seconds, reached about 1.07 GiB peak process RSS,
and wrote 3,287,700 CSV rows in an 847 MB file.
Adding observation counts took the export to about 50 s and added
19.7 MB. All original columns matched. The live Ligurian shortlist and
evidence remained byte-identical.

A separate scale trial joined the 99,896 in-bounds GeoNames Europe towns
to a synthetic ranking of all 12,645 town-linked cells. The top-20 limit
produced 71 provisional towns and the evidence covered all 99,896
candidates. Two runs produced byte-identical CSVs. The first export took
0.86 seconds. Peak process RSS across both runs was about 184 MiB, and the
evidence CSV was 17.1 MB. This measures the local town join and export,
with synthetic scores in place of historical ERA5 results.
Using the full two-window ranking CSV from the synthetic benchmark, the
town export took 9.7 seconds and reached about 217 MiB peak process RSS.
All towns tied within the cutoff on synthetic scores.

### Representative European sample

The 2026-12-16 Tuks probe used 20 towns from the dated GeoNames candidate
list below. Their 19 predicted cells spanned 28.00–78.25° N and
31.25° W–56.25° E, including islands, mainland coastal sites and inland
locations. The maximum measured town-to-centre distance was 14.017 km.
All town requests selected their predicted cell. Every daily value and
unit agreed with the respective native-grid request for all of 2016 and
February 28 through March 1, 2024. Sanremo and Ospedaletti remained
distinct towns in the same cell.

| Sample group | Towns and GeoNames IDs |
| --- | --- |
| Atlantic and islands | Santa Cruz das Flores `3372643`, Ponta Delgada `6941014`, Funchal `2267827`, Las Palmas de Gran Canaria `2515270`, Reykjavík `3413829`, Tórshavn `2611396` |
| Nordic and Arctic | Bergen `3161732`, Tromsø `3133895`, Longyearbyen `2729907`, Kiruna `605155`, Oulu `643492` |
| Inland | Prague `3067696`, Warsaw `756135`, Perm `511196`, Ufa `479561` |
| Mediterranean | Athens `264371`, Valletta `2562305`, Limassol `146384`, Sanremo `3167777`, Ospedaletti `3171839` |

The full-year request returned 6,954 complete cell-days in 355,123 response
bytes. The batch took 0.53 s and the batch plus individual verification
took 2.91 s with 48.4 MiB client peak RSS. The leap-day request added
57 complete cell-days. Ten annual grid imports produced 69,407 complete,
unique cell-days in 10.85 s and 1,498,880 Parquet bytes. These measurements
are consistent with the earlier Ligurian forecast for local time and space.
The host load during a prolonged import still needs verification.

The nine complete winters in the 10-year window contain 812 dates per
cell. Kiruna recorded 169 zero-daylight dates, Tromsø 409 and Longyearbyen
690. All three had 812 usable sunshine-hour values with no missing dates
or inputs. Each was unranked by sunny days because none of its winters had
a valid sunshine fraction on every date. Each was ranked by sunshine hours.
The historical console and CSV expose the observation counts behind those
outcomes.

### Candidate town coverage

For this ERA5 study the [GeoNames probe](../../scripts/probe_geonames_cells.py)
used `cities500.zip` and `countryInfo.txt` from 2026-12-16. It clipped
populated places to the European archive and matched native centres by
Open-Meteo quarter-degree rounding. Exact half-cell ties go north or east.
Cell IDs encode domain, row and column. Measure great-circle kilometres
to the returned centre. The initial proposed cutoff was 25 km. Review
any conflicting API match before shortlisting.

[GeoNames extract specification and license](https://download.geonames.org/export/dump/readme.txt) ·
[GeoNames country definitions](https://download.geonames.org/export/dump/countryInfo.txt) ·
[Pinned native-grid rounding](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Domains/RegularGrid.swift#L59-L84)

| Candidate scope | Towns in bounds | Distinct ERA5 cells | Shared cells | 2016–2025 cell-days |
| --- | ---: | ---: | ---: | ---: |
| GeoNames Europe within the archive bounds | 99,896 | 12,645 | 9,126 | 46,192,185 |
| Same scope with Türkiye added within the bounds | 104,246 | 13,822 | 9,901 | 50,491,766 |

For the first scope, scaling the live historical 20-cell result gives
roughly 1.02 GB of local Parquet and two hours for the serial import at
the observed Ligurian rate. The response size implies about 2.39 GB of
network transfer. These estimates assume similar coverage, compression and
latency across Europe. They exclude analysis and CSV export, and the
20-cell run gives no measurement of sustained Ubuntu load.

Both variants had 1,536 towns outside the archive envelope, and every
in-bounds nearest-centre match was within 17.605 km. Sanremo and Ospedaletti
matched cell `copernicus_era5:535:751`, at 7.79 km and 6.34 km from its
centre respectively. Genoa matched `copernicus_era5:538:756`, outside the
Ligurian test tile. These offline matches reproduce the pilot API
coordinates for those towns.

```sh
uv run python scripts/probe_geonames_cells.py \
  .tmp/geonames/cities500.zip .tmp/geonames/countryInfo.txt
```

Add `--include-country TR` to replay the second variant. The snapshot
was attributed to GeoNames under CC BY 4.0. Use the SHA-256 values below
to identify the inputs to this measurement. A fresh download can produce
different counts.

Add `--cells-csv .tmp/candidate-cells.csv` to write the distinct candidate
centres in native row and column order using the shortlist schema. Add
`--towns-csv .tmp/candidate-towns.csv` to retain the eligible in-bounds
towns with their GeoNames IDs and requested coordinates.
The [bounded importer](../../README.md#replay-a-bounded-era5-pilot-tile) requires
exact native centres and their corresponding IDs. Evaluate the live tile
before importing the full list.

| GeoNames input | SHA-256 |
| --- | --- |
| `cities500.zip` | `6083a3621e21cfbfaddcae58afdbca580d363a2e87aee452c83438c815a988aa` |
| `countryInfo.txt` | `79f8f59ea01cbb40438bf1856dd6c2ff201f03f8fc72d0530b2646aaf603ef04` |

### Matching rules for a selected shortlist

For this IFS shortlist, use a dated GeoNames `cities500.zip` snapshot.
Keep each `geonameid`, name, country, feature code and point. Attribute
GeoNames under CC BY 4.0. Record archive hash and download date.

Join on verified native IFS grid ID. Keep all towns sharing a cell and
record each great-circle distance to centre. Nearest-cell matching can
place a land town in a coastal cell at zero model elevation. The hosted
IFS probe observed this for Santa Cruz das Flores and Tórshavn, both
complete in 2017. Consider including cells reached by eligible coastal
or island towns and flag those cases for review.

Give an explicit reason for unmatched towns outside the distance or area
or lacking a result. If import returns another cell, report both IDs and
withhold the town from the verified shortlist until resolved.

Select area, ranking window, metric, rank limit and distance cutoff per
request. Include ties at the limit.

[GeoNames extract specification and license](https://download.geonames.org/export/dump/readme.txt)

### Bounded shortlist verification

The [shortlist workflow](../../README.md#export-towns-from-ranked-cells)
takes an explicit ranking window, month or winter, rank limit and distance
cutoff. Every town in a cell tied at the limit is eligible. The first export
is provisional and includes a separate CSV with both matches and exclusions.
Supply a bounded `compare` CSV to keep only towns with complete coverage
whose returned cell agrees with the predicted IFS cell. The evidence shows
the observed cell IDs, verification dates and coverage, including cases held
out for mismatched coordinates, cells or incomplete data.

The hosted 2017 European sample returned four towns tied at rank 1 with
26 sunny days in December. A cutoff of rank 6 also included Sanremo and
Seborga, which shared one cell and had 23 sunny days each. The seven
included towns were individually imported for all 31 December dates
on the same hosted source. Their verification preserved all identities,
returned cell IDs, coverage and December sunny-day totals. Two offline
verification runs produced identical shortlist and evidence CSVs.
Longyearbyen, Tromsø and Kiruna had 31, 31 and 21 days of zero daylight
respectively. They lacked a sunny-day rank and had complete coverage
and ranks by sunshine hours. The rank limits here apply to the bounded
verification sample.
