# Sunward

Sunward is a CLI project for comparing sunny, dry and mild winter days across
European locations. The [European Climate Explorer specification](docs/specs/european-climate-explorer-spec.md)
describes the ERA5 pilot. The historical comparison uses ECMWF IFS from
2017 and runs offline after import.

The local browser app is in development and reuses cached weather data.
See [B · Interactive MVP](docs/specs/interactive-climate-explorer-mvp-spec.md)
and [C · Full product](docs/specs/interactive-climate-explorer-full-spec.md)
for the agreed scope and draft acceptance checks.

## Open-Meteo IFS deployment

The [deployment runbook](open_meteo_deployment/README.md) covers fetching
the European IFS archive from 2017 and restarting the Ubuntu service with
`./refresh.sh`. The
[client environment example](.env.example) gives the endpoint setting.

## Local setup

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository
root. The project uses Python 3.13 for development.

```sh
uv sync --locked --group dev
uv run sunward --help
uv run sunward --version
```

## Run the local explorer

From the repository root install the Python environment above and build
the UI with Node and npm. Repeat the build after changing the UI.

```sh
(cd web && npm ci && npm run build)
uv run sunward explore
```

The Python process serves the built files on `http://127.0.0.1:8765` and
opens the default browser. If the browser stays closed, open the printed
URL. Stop with Control-C. Use `--no-browser` for a manual launch or
`--port` to choose another available port. No Node process runs alongside
the app. By default the local cache is `.sunward-cache/` and the dataset
is `ifs-europe-no-fr-es-december`. See `uv run sunward explore --help`.

The December export supports the original filtered study. To change
country exclusions freely, set `SUNWARD_GEONAMES` to a directory with
the dated `cities500.zip` and `countryInfo.txt` files, or pass
`--geonames DIRECTORY`. The app recognises the December 16, 2026 snapshot.
Specify `--catalogue-date YYYY-MM-DD` for another snapshot. GeoNames
populated places are matched by native IFS centre within 25 km.
[Source and attribution](docs/specs/european-climate-explorer-follow-on.md#matching-rules-for-a-selected-shortlist)

Open **Search area** to include countries or change exclusions for this
search. **Save exclusions as defaults** changes the starting exclusions
for future searches. The personal database lives under
`~/Library/Application Support/Sunward/` unless you pass `--workspace`.
To test geography with the full catalogue, set `SUNWARD_GEONAMES` to its
absolute path before running the browser suite.

From `web/`, run `npm run typecheck`, `npm test`, `npm run build` and
`npm run e2e`. Install the test browser once with `npx playwright install chromium`.
The browser tests start their own Python server on port 18765. From the
repository root, `uv run pytest --no-cov tests/replay_december.py` runs
the optional full study comparison using the local December files and
the saved reliability export. With those files present, use
`SUNWARD_STUDY=1 npm run e2e` in `web/` to include the full browser replay.
No archive connection is needed.

## Import and compare ECMWF IFS from 2017

Use the existing Tuks archive and import the shortlist and dates you need.
The CLI appends `/v1/archive` to `OPEN_METEO_BASE_URL`. To add towns or
dates, use the same endpoint, dataset and archive revision. Start a fresh
dataset when the endpoint or archive revision changes. Use `./refresh.sh`
on Ubuntu when you need newer published IFS files.
[Deployment runbook](open_meteo_deployment/README.md)

The example adds one year for the towns in the input CSV. Supply only the
towns and dates you need to import. Keep Sanremo in the comparison CSV to
show it as the reference. Keep the requested coordinates for each location
ID consistent across imports and comparisons. If a location moves, give it
a new ID or import it into a new dataset. For an older cache that already
mixes coordinates under one ID, reimport the affected location into a new
dataset.

```sh
export OPEN_METEO_BASE_URL=https://meteo.tuks.cz
archive_revision=tuks-ifs-observed-2026-12-17
dataset="ifs-shortlist-$archive_revision"
uv run sunward import examples/pilot.csv --model ecmwf_ifs --dataset "$dataset" \
  --archive-revision "$archive_revision" --start 2025-01-01 --end 2025-12-31
```

With the corresponding years cached, compare 2017–2025 and 2021–2025
offline. The windows contain eight and four complete December–February
winters, labelled by their January year. Each metric averages over complete
periods and reports coverage. The import summary identifies missing data
if a requested date is unavailable.

```sh
mkdir -p .tmp
uv run sunward compare-history examples/pilot.csv --dataset "$dataset" \
  --end-year 2025 --window-years 9 --window-years 5 \
  --rank-by sunny-days --csv .tmp/ifs-history.csv
```

## Compare year-to-year reliability offline

Use `--reliability 12` to see how December varies from year to year.
The example uses the local December discovery cache for Europe excluding
France and Spain. For another cache, supply its shortlist, dataset and
reference ID.

```sh
run=.sunward-cache/discovery-europe-no-fr-es-december
uv run sunward compare-history "$run/cells.csv" --dataset ifs-europe-no-fr-es-december \
  --end-year 2025 --window-years 9 --window-years 5 \
  --reference-id ecmwf_ifs:o1280:656:57 --rank-by pleasant-winter-days \
  --reliability 12 --csv "$run/analysis/december-reliability.csv"
```

The rank uses the mean count of pleasant days per December. The default
requires at least 50% of daylight with sunshine, under 1 mm of precipitation
and a high of at least 15 °C. Compare the minimum, median and population
standard deviation to see how much the count varies. The CSV includes all
years tied for the minimum and annual totals for the selected metric.

The longest gloomy run counts consecutive days with under one hour of
sunshine. It uses its own sample of periods with complete sunshine data.
The CSV gives each year's longest run. Use `01` through `12` for one month
or `winter` for December through February, labelled by January year.
Each period starts a new run. Only complete periods contribute to each
statistic. Partial samples show their counts and receive no rank for an
incomplete ranking metric. [Reliability rules](docs/specs/european-climate-explorer-follow-on.md#year-to-year-reliability)

## Import a bounded IFS tile

For a requested discovery area, use a CSV of native O1280 cell centres.
This example ranks two cells for one year. Reuse the dataset and archive
revision to add cells or years. `import-grid` skips cells that already
have complete coverage for the requested period. `--progress` reports
status on stderr and leaves the JSON summary on stdout.

```sh
export OPEN_METEO_BASE_URL=https://meteo.tuks.cz
archive_revision=tuks-ifs-observed-2026-12-17
mkdir -p .tmp
cat > .tmp/pilot-ifs-cells.csv <<'CSV'
location_id,name,latitude,longitude
ecmwf_ifs:o1280:656:57,Sanremo reference cell,43.83128,7.760968
ecmwf_ifs:o1280:648:65,Genoa cell,44.393673,8.958652
CSV
uv run sunward import-grid .tmp/pilot-ifs-cells.csv --model ecmwf_ifs --dataset ifs-grid-pilot \
  --archive-revision "$archive_revision" --start 2025-01-01 --end 2025-12-31 --progress
uv run sunward compare-history .tmp/pilot-ifs-cells.csv --dataset ifs-grid-pilot \
  --end-year 2025 --window-years 1 --reference-id ecmwf_ifs:o1280:656:57 \
  --csv .tmp/pilot-ifs-ranks.csv
```

To build an IFS cell list from towns, place the
[GeoNames inputs](docs/specs/european-climate-explorer-follow-on.md#candidate-town-coverage)
in `.tmp/geonames/` and export the candidate lists. The current discovery
scope excludes France and Spain, including their islands. Select the cells
for your area from `.tmp/ifs-candidate-cells.csv` before importing and use
the corresponding towns CSV for the shortlist.

```sh
uv run python scripts/probe_geonames_cells.py \
  .tmp/geonames/cities500.zip .tmp/geonames/countryInfo.txt --model ecmwf_ifs \
  --exclude-country FR --exclude-country ES \
  --cells-csv .tmp/ifs-candidate-cells.csv --towns-csv .tmp/ifs-candidate-towns.csv
```

## Export towns from ranked cells

Select a historical window, period and rank limit for the cached grid
ranking. The export includes ties at the limit and preserves distinct
towns that share a cell.

```sh
awk -F, 'NR == 1 || $1 == "sanremo" || $1 == "genoa"' examples/pilot.csv > .tmp/pilot-ifs-towns.csv
uv run sunward shortlist-towns .tmp/pilot-ifs-towns.csv .tmp/pilot-ifs-ranks.csv \
  --end-year 2025 --window-years 1 --period 12 --max-rank 2 --max-distance-km 25 \
  --csv .tmp/ranked-towns.csv --evidence .tmp/town-matches.csv
```

If you have a town comparison from the same endpoint and archive revision,
you can supply it with `--verify-with` to match returned cells and coverage.
The evidence CSV records the result for each candidate.

## Run the 2025 pilot

The [pilot shortlist](examples/pilot.csv) contains Nice, Sanremo and Genoa.
This earlier workflow uses ERA5. The commands below use the hosted
ERA5 archive and a separate dataset. To replay an existing pilot cache
offline, run the comparison with the dataset you originally imported.

```sh
export OPEN_METEO_BASE_URL=https://archive-api.open-meteo.com
era5_dataset=era5-hosted-pilot
uv run sunward diagnose --model era5
uv run sunward import examples/pilot.csv --model era5 --dataset "$era5_dataset" \
  --start 2025-01-01 --end 2025-12-31
```

The diagnostic checks Sanremo on December 29–31, 2025. Use `--start` and
`--end` to select other UTC dates. A complete diagnostic and a complete
import exit with code zero. Responses with gaps or request failures exit
with code one and report coverage or the error for each affected location.

The import writes Parquet under the ignored `.sunward-cache/` directory.
Successful locations remain available after an interrupted import.
Rerunning the import merges days by dataset and location ID. A refresh with
matching provenance keeps previously validated observations when the incoming
values are unavailable. The import summary reports coverage of the incoming
response. An overlapping response with conflicting provenance leaves the
published location intact and reports `provenance_conflict`. Retry with the
original source and coordinates or select a new dataset. Use the same
`--dataset` and `--cache-dir` on import and comparison to select a different
cache. The defaults are `pilot` and `.sunward-cache/`.

The December comparison and its CSV export run offline.

```sh
unset OPEN_METEO_BASE_URL
uv run sunward compare examples/pilot.csv --dataset "$era5_dataset" --month 2025-12 \
  --rank-by sunny-days --csv .sunward-cache/december-2025-era5.csv
```

Use `--year YYYY` or `--start YYYY-MM-DD --end YYYY-MM-DD` for other
inclusive UTC periods. The ranking options are `sunny-days`,
`sunshine-hours` and `pleasant-winter-days`. For example,
`--sunny-fraction 0.8` raises the sunny threshold to 80 percent using
the same cached days. The report shows the selected thresholds and coverage
for each metric. Locations with incomplete coverage for the ranking metric
appear without a rank. The software tests use explicitly synthetic weather
responses and shortlists.

## Replay a bounded ERA5 pilot tile

The following ERA5 example replays the pilot. For the IFS archive,
use the [IFS discovery workflow](#import-a-bounded-ifs-tile).

After the archive passes its diagnostics, use a shortlist CSV of exact ERA5
centres with native cell IDs. Use a separate dataset for cells. The archive
revision identifies the snapshot served by your endpoint, and the same
revision and dataset allow an interrupted import to resume. Each request
covers up to 20 cells and the selected interval can be at most 366 days.

```sh
export OPEN_METEO_BASE_URL=https://archive-api.open-meteo.com
mkdir -p .tmp
cat > .tmp/pilot-cells.csv <<'CSV'
location_id,name,latitude,longitude
copernicus_era5:535:751,Sanremo reference cell,43.75,7.75
copernicus_era5:535:752,Adjacent cell,43.75,8.0
CSV
uv run sunward import-grid .tmp/pilot-cells.csv --model era5 --dataset era5-hosted-grid-pilot \
  --archive-revision hosted-era5-2025 --start 2025-01-01 --end 2025-12-31
unset OPEN_METEO_BASE_URL
uv run sunward compare-history .tmp/pilot-cells.csv --dataset era5-hosted-grid-pilot \
  --end-year 2025 --window-years 1 --reference-id copernicus_era5:535:751 \
  --csv .tmp/pilot-cell-ranks.csv
```

The import reports complete, incomplete and failed batches. Run the same
command again to retry cells with coverage gaps. A changed endpoint or
archive revision needs a new dataset. The GeoNames discovery probe can
export candidate cells using `--cells-csv` and their towns using `--towns-csv`.

## Verification

To walk through the import, offline reports and CSV exports with synthetic
weather, run this test from the project root. It uses a temporary cache and
shortlist and checks the full CLI workflow with a controlled archive response.

```sh
uv run pytest --no-cov tests/unit/test_archive_cli.py -k synthetic_offline_report_and_export
```

Run the quality gate with `make quality`, or run its checks individually.

```sh
uv run ruff format --check .
uv run ruff check .
uv run ty check src tests
uv run lint-imports
uv run pytest
```

Install the commit hooks with
`uv run pre-commit install` and run them on tracked files with `make pre-commit`.
Use `make deps-tree`, `make deps-outdated` and `make deps-audit` to inspect
dependencies.

## Architecture

`src/sunward/adapters/inbound/cli` owns the command-line entry point.
`src/sunward/features` will hold feature slices, each with its own domain,
application use cases and ports, and adapters. Shared domain concepts and
dependency wiring belong in `shared_kernel` and `bootstrap`, respectively.
