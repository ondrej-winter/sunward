# European Climate Explorer follow-on proposal

**SUNWARD-SPEC-002 · Draft · 2026-12-16**

Extend the [accepted pilot](european-climate-explorer-spec.md) to historical
shortlist comparisons against Sanremo and discovery for selected areas.
Use the existing Tuks archive and add town observations, native cells, or
dates when a comparison needs them. A Europe-wide scan is a separate
follow-on. Reuse the same endpoint, dataset and archive revision for
[on-demand imports](../../README.md#import-and-compare-ecmwf-ifs-from-2017).
If newer IFS files are needed, the operator can
[refresh the Ubuntu archive](../../open_meteo_deployment/README.md)
before importing the requested dates.

## Follow-on status

As of 2026-12-24 the active workflow uses IFS. The earlier ERA5 archive
and full-grid checks are [historical work](#era5-verification-limits).
They do not gate on-demand IFS comparisons.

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

Use only the ECMWF IFS 9 km operational archive from January 1, 2017, for
European historical comparisons. Use Nice, Sanremo and Genoa for the
baseline and add towns on demand. Keep the UTC days and metric thresholds.
With December 31, 2025 as the comparison end, use 2017–2025 and
2021–2025. The first possible 10-year
window ends December 31, 2026 after the full year is available.

Show January through December separately, and show December–February as
the winter season. Label each winter by its January year and include it
only when its entire interval lies in the window. The initial windows
contain eight and four possible winters. December 2025 still contributes
to the December monthly summary. ECMWF changes the operational model
between cycles, so comparisons describe the archived estimates over each
period. [ECMWF model changes](https://www.ecmwf.int/en/forecasts/documentation-and-support/changes-ecmwf-model) ·
[Open-Meteo IFS archive](https://open-meteo.com/en/docs/historical-weather-api#data_sources)

Apply the existing predicates to individual days. Within each window, weight
complete months or winters equally for each metric. Average
period totals for day counts and sunshine hours. Average the period's daily
temperature averages for temperature. For example, each complete February
contributes one February sunny-day total, including February 29 when present.
Show the underlying valid and expected days and eligible and expected periods
per metric. Display partial estimates when at least one period qualifies,
withhold the rank when any expected period is ineligible for the selected
metric, and report unavailable when none qualifies. Compare Sanremo using
the same rules and show its coverage alongside the comparison.

For IFS, compute each temperature minimum and maximum from the 24 hourly
temperature values on that UTC date. Apply that method throughout the
study. A day with a missing or ambiguous hour has unavailable extrema.
Preserve extrema for other days with 24 verifiable observations. Keep the IFS
daily mean temperature, sunshine duration, daylight duration and
precipitation from the same API response.

### Command and export

Import with `sunward import SHORTLIST --model ecmwf_ifs` into a separate
dataset. Each IFS town dataset binds its source endpoint and any supplied
`--archive-revision` value. Resume on the same endpoint and revision.
An earlier IFS cache with one recorded endpoint can resume from that endpoint.
An archive revision is recorded at import time for a fresh dataset. Use
the same endpoint and revision when adding towns or dates to that dataset.
Use `sunward compare-history SHORTLIST --end-year 2025 --window-years 9
--window-years 5 --dataset ifs-europe-2017-2025 --csv PATH`. Reuse the
existing cache, ranking and threshold flags. The console shows the selected
ranking metric for each month and for winter, with Sanremo marked when
included in the shortlist. The CSV has one row per location, window, month
or season type, and metric. It includes the value, valid and expected days
across all candidate periods, eligible and expected periods, and coverage
status. Rank and exclusion fields identify the outcome for the selected
ranking metric within each window and period type. Include the model, source
URLs, archive revision, returned grid cells, shortlist coordinates, thresholds and reference
identity. A one-year window has no complete cross-year winter and reports its
winter result as unavailable. Preserve the existing single-period command.

For each window and period type, report missing dates, returned dates with
missing inputs, and dates with measured zero daylight. Count these across
all expected periods. Zero daylight leaves sunshine fraction undefined
and can exclude a period from fraction-based rankings. Those days still
contribute usable observations to sunshine hours and gloomy days.

### Year-to-year reliability

The December 2026 follow-up requests X2 for the cached December study.
The following reporting choices apply to the offline comparison.

- **X2-R1** For a selected calendar month or winter, show the selected
  ranking metric's complete period totals by year, minimum and all years
  attaining it, median and population standard deviation. Keep the existing
  mean, coverage and rank rules. Label winters by their January year.
- **X2-R2** Report each complete sunshine period's longest run of consecutive
  UTC days below the gloomy threshold (default one hour of sunshine) and
  the maximum across those periods. Reset at each period boundary. A run
  may cross New Year within one winter. An absent date or missing sunshine
  excludes that period from streak statistics. Zero daylight still permits
  a streak measurement when sunshine is present.
- **X2-R3** Show both sample sizes and leave unavailable statistics blank
  in CSV. One complete period has zero observed spread. Include the
  reference, thresholds and archive metadata for offline reuse.

**X2-AC1** Check known totals, tied worst years, even and odd medians,
single-period spread, and a fully missing location. Check the same results
in the console and CSV. **X2-AC2** Exercise a date gap, missing inputs,
zero daylight, an exact threshold, and a gloomy run across December and
January. Confirm the month and winter boundaries and independent coverage.
**X2-AC3** Replay the filtered European December cache offline, reconcile
the means with the historical export and compare both windows to Sanremo.

### December reliability (X2)

The December study excludes towns in France and Spain, including their
islands, before selecting cells. It retains cross-border cells reached
by eligible towns. The study covers 77,099 towns in 30,401 IFS cells.
The 2017–2025 cache holds 8,481,879 daily observations. Run the
[offline comparison](../../README.md#compare-year-to-year-reliability-offline)
to compare the two windows using the
[X2 rules](#year-to-year-reliability).

On 2026-12-22 both windows reproduced the earlier pleasant-day means and
coverage across 60,802 results. An independent pass over the daily rows
confirmed each yearly count and longest gloomy spell. In each window
30,284 cells qualified for a pleasant-day rank. The other 117 had days
with zero daylight. All 30,401 cells had complete sunshine observations
for measuring gloomy spells.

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
[IFS deployment runbook](../../open_meteo_deployment/README.md) ·
[Open-Meteo public data](https://github.com/open-meteo/open-data) ·
[Pinned regional block selection](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/SyncBoundingBox.swift)

### Self-hosted IFS acceptance

On 2026-12-17, Tuks returned all six fields with the expected units and
UTC dates on January 1–2, 2017, December 31, 2017 through January 1,
2018, January 15, 2019, February 29, 2020, December 31, 2025 and
December 15, 2026. The three-town 2017–2025 import returned 9,861 unique,
complete daily rows. Two offline runs produced identical console and
CSV exports with 780 report rows. The revision label
`tuks-ifs-observed-2026-12-17` identifies this endpoint observation.
Host mount and disk checks are available in the deployment runbook for
operational troubleshooting.

The deployed crop was also checked at each of its four sides. Santa Cruz
das Flores, Perm, Longyearbyen and Las Palmas de Gran Canaria had all
six fields on January 1, 2017, February 29, 2024 and December 15, 2026.
Four native centres well outside the western, eastern, northern and
southern bounds returned only calculated daylight on those same dates.
This samples the regional crop on Tuks across historical and recent files.

The hosted and Tuks shortlists returned the same cells and identical
daylight, temperature and precipitation values throughout. Sunshine
duration differed on 8,999 of 9,861 days, changing the sunny-day threshold
outcome on 57 days. Eight of the 78 monthly and winter sunny-day ranking
rows changed rank. On Genoa's largest-difference day, December 22, 2023,
hourly direct radiation matched, and derived direct normal irradiance
and sunshine duration differed. This spot check establishes a difference
in the derived values. Use the same endpoint and revision throughout
each comparison and town verification.

Controlled IFS tests rejected a second source even for disjoint dates,
recovered transient failures and retried exhausted tiles on resume.
The CLI reported progress on stderr while preserving the JSON summary
on stdout. A local rehearsal with stored daily values and synthetic
hourly temperatures reproduced the 780 rows. The live checks above
used observations from Tuks.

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

Totals include the boundary temperature objects and ancillary static
files. They exclude container layers, filesystem overhead and transient
work files. If the historical stage is promoted by rename on the same
filesystem, budget one historical copy plus the retained 2025 archive
(about 10.64 GiB). Copying the stage to a separate serving path uses a full
copy on each filesystem concurrently. A separate refresh of an already
published historical archive also uses two historical copies. For whole
files, a sync limited to one concurrent whole-file download can still need
space for one in-progress object while an older copy of that object exists.
Keep the current 2025 config and archive together for rollback.

**Initial archive** · The operator reported 100 GB available and chose to
start with ten years in Europe. Use a separate staging directory and the
regional box `27,-32,82,60` for the first sample and full run. Promote the
directory by serving it through a read-only mount in a separate Compose
project. Regional sync retains the original grid and copies
whole compressed blocks for selected cells. It can fall back to a whole
object for an unsupported layout. Measure transfer bytes and peak staging
space for both annual and chunk files before estimating the regional full run.
Use whole global files if measured regional results fail the grid, coverage
or reproducibility checks and the operator can fit the chosen window. A
compatible operator-supplied archive can use the same diagnostic checks.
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
uses the same 24-hour temperature method for town and cell requests.
The grid dataset records the IFS revision used for resume. Offline
fixtures verify that an unexpected cell is rejected, a complete batch
is skipped on rerun, and town verification keeps distinct towns that
share a cell. The IFS verification comparison records the actual source
for the selected dates and uses the same revision label as the grid.
The town evidence records source and revision mismatches before holding
the affected towns out. A local replay of captured hourly IFS temperatures for
the three pilot towns reproduced all six stored fields on January 1–2,
2017, February 29, 2020 and December 31, 2025.

The [Ligurian probe](../../scripts/probe_ligurian_tile.py) measures
one 20-cell IFS request using O1280 rows 655–658 and columns 55–59. It
checks matching daily values and units for three individual native
centres and towns whose returned centres lie within the tile. The
predicted matches put Sanremo and Seborga in one cell and Ospedaletti
in a neighboring cell. Genoa lies outside the tile. The probe records
both predicted and returned IDs, the compressed response-body size
when HTTP compression is active, the decoded JSON and CSV sizes,
batch elapsed time and client peak memory.

The [representative IFS shortlist](../../examples/ifs-europe-sample.csv)
uses 20 towns from the dated [GeoNames snapshot](#candidate-town-coverage).
Its 19 predicted cells span the Atlantic islands, northern and inland
Europe, and the Mediterranean. Sanremo and Seborga share a predicted
cell. Run the same probe with `--towns` to check the town matches on the
live archive. This also produces a native-centre shortlist for an
import and ranking replay. The full-year sample expects 6,935 cell-days.
Local fixtures verify that an unexpected town cell produces a failing
exit status and that the report identifies the affected town.

On 2026-12-16, the hosted Open-Meteo IFS archive returned all 38
cell-days for January 1–2, 2017. All 20 towns resolved to their predicted
cells. The six fields and their units agreed with the batch for each
town and for the three individually queried centres. Longyearbyen and
Tromsø returned zero daylight and zero sunshine on both days. The batch
transferred 3,573 response bytes in 2.69 s. Replaying the captured batch
through `import-grid` wrote all 38 daily rows, skipped all 19 cells on
resume and produced identical reports on two offline runs.

The full 2017 hosted probe returned all 6,935 cell-days and the same
20 town matches. Its batch transferred 679,245 bytes in 2.92 s and
decoded to 4,245,323 JSON bytes. The entire probe took 9.21 s with
about 83 MiB peak client memory. Replaying the captured batch wrote
281,550 Parquet bytes and skipped all 19 cells on resume. The two
offline ranking CSVs and console reports matched across 2,470 rows.
All 130 Sanremo metric rows matched the existing hosted shortlist
on values, coverage and native cell identity. Measure the same annual
sample on Tuks before estimating its production load.

Extending the same hosted sample through 2025 produced 62,453 unique
cell-days with all six fields present. Two offline runs produced
identical reports with 4,940 rows. All 260 Sanremo metric rows agreed
with the separate hosted shortlist. The nine- and five-year results
included eight and four complete winters, covering 722 and 361
days per cell. The hosted API returned HTTP 429 during the initial run.
Pausing between annual requests allowed the import to resume with the
same cache and finish. The hosted limits apply to these trials.
[Open-Meteo request limits](https://open-meteo.com/en/pricing)

### Self-hosted IFS discovery

On 2026-12-17 the two annual Tuks probes returned complete data for
all cells and matched all tested towns to their predicted centres.
Three individual native-centre requests per sample agreed with their
batch results on all six fields.

| 2017 sample | Cell-days | Batch response bytes transferred | Batch time | Probe time |
| --- | ---: | ---: | ---: | ---: |
| 20 Ligurian cells | 7,300 | 705,422 | 1.21 s | 2.19 s |
| 19 representative European cells | 6,935 | 677,934 | 1.94 s | 5.54 s |

Both captures imported and resumed locally with every cell complete.
Each gave identical offline ranking reports on rerun, and its 130
Sanremo metric rows matched the Tuks town shortlist. In the European
sample Athens and Valletta tied at rank 1 with 27 sunny days in
December 2017. The rank-6 trial kept seven verified towns and all 217
individual daily observations. Sanremo and Seborga shared a native
cell, rank 6 and 23 sunny days. The two offline shortlist and evidence
exports matched byte-for-byte.

Extending the same 19 Tuks cells through 2025 produced 62,453 unique
cell-days with all six fields. Two offline runs produced identical
4,940-row reports, and all 260 Sanremo metric rows matched the
separately imported Tuks shortlist. The nine- and five-year sunshine-hour
reports used 722 and 361 winter days per cell, respectively. A cached
2025 rerun skipped all 19 cells without writing rows or sending requests.

For the December comparison at a cutoff of rank 5, the nine-year ranking
produced seven verified towns and the five-year ranking produced six.
Athens tied with the shared Sanremo and Seborga cell at rank 5 in the
nine-year window and placed sixth in the five-year window. All 217
individual December 2025 town-days matched their native cells on all six
fields. Both shortlist and evidence exports replayed byte-for-byte for
each window.

At the European sample's rate, 17,631 serial batches would transfer
about 12 GB of HTTP responses and take about 9.5 hours in the batch
requests. The eight further one-tile annual imports took 2.85–4.17 s
each, averaging 3.51 s including client processing and writes. Applying
that mean to the full batch count gives about 17 hours. Both figures
scale a single tile and do not measure full-run time or Ubuntu load.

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

A local synthetic run covered GeoNames Europe within the archive bounds
before the French and Spanish exclusions. The
39,161-cell cache held 128,722,207 daily rows in 3.12 GB of Parquet.
The resume scan found all completed 2025 cells in 3.46 s. Ranking
the nine- and five-year windows took 157 s, used 3.15 GiB peak
process memory and wrote 10,181,860 rows in a 4.09 GB CSV. The
offline December town join took 35 s, used 270 MiB peak process memory
and wrote one evidence row per town. The file sizes and timings apply
to the synthetic Mac run. With up to 20 cells per request, the request
counts in the table cover nine calendar years before any retries.
These measurements describe the earlier Europe-scale feasibility work.

On the same 39,161-file cache, the resume scan for 2025 found all
completed cells in each of three runs. Limiting the scan to 512 files
at a time reduced peak process memory from 1,949 MiB to 194 MiB.
Median elapsed time rose from 2.87 s to 4.14 s. A separate CLI replay
confirmed all 39,161 cached cells for each of the nine years in 45.24 s
with 220 MiB peak process memory, no HTTP requests and no writes.

A separate local write trial ran the normal `import-grid` command for
500 candidate cells. It replayed captured IFS weather through a local
HTTP fixture, substituting coordinates and dates. Writing the first
year took 8.90 s, appending a second took 9.79 s and the cached rerun
took 0.05 s with zero requests and writes. The final cache contained
365,000 complete unique cell-days in 12.05 MB. Peak client memory across
the three stages was 375 MiB. This isolates the client code and storage
from network and Ubuntu service work.

A full-size local replay used the same fixture method for the 39,161
GeoNames Europe cells in 2017. The normal importer processed 1,959
tiles and wrote 14,293,765 unique complete cell-days in 712 s. The
cache occupied 585 MB, and the final JSON summary was 34.7 MB.
The fixture process reached 564 MiB peak memory. A separate resume
found every cell already complete in 3.61 s with zero requests or
writes. This measures a cold annual import and a cached resume on the Mac.

A paired 500-cell 2025 replay wrote 182,500 rows in 8.98 s to a fresh cache
and in 10.82 s when appending to eight cached years. The latter held
1,643,500 unique cell-days. Comparing the stored rows confirmed that
the earlier years stayed intact and the new year matched the cold import.
Measure self-hosted request time and load before setting the full-run
budget.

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

The [GeoNames probe](../../scripts/probe_geonames_cells.py)
used the 2026-12-16 `cities500.zip` and `countryInfo.txt` snapshots. It
selects populated places, clips them to the European archive envelope,
and matches them to native ERA5 centres. The cell ID includes the domain,
row and column. The rule uses the same quarter-degree rounding as
Open-Meteo. Exact half-cell ties go north or east. Distances are great-circle
kilometres to the returned native centre. The initial proposed cutoff is
25 km. A verified API result with a different cell still needs review
before the town is included in a shortlist.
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

Use a dated GeoNames `cities500.zip` snapshot for populated places and
retain each `geonameid`, name, country, feature code and point. Attribute
GeoNames under CC BY 4.0 and record the archive hash and download date. Join
on the verified native IFS grid ID, preserve multiple towns per cell and
record great-circle distance from the town to the cell centre. The pilot's
nearest-cell behavior can place a land town in a coastal cell with model
elevation zero. The hosted IFS probe observed this for Santa Cruz das
Flores and Tórshavn, both with complete 2017 coverage. Consider including
cells reached by eligible coastal or island towns and flag those cases
for review. A town outside the agreed
distance, outside the selected area, or without a matching result should
have an explicit unmatched reason. If the town import resolves to another
cell, report both IDs and hold the town out of the verified shortlist until
the discrepancy is resolved.

For each request, select the area, ranking window, metric, rank limit and
distance cutoff. Include cells tied at the rank limit.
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
