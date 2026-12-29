# Sunward

Sunward compares historical weather across European towns. [Deploy the
web app](DEPLOY.md) once and open its HTTPS address from any
browser. Anyone who can reach the app can start downloads without signing in.
The server builds the European catalogue and caches weather.
Each browser keeps its own saved searches, favourites and country defaults.
The browser needs no Sunward installation or weather files.

The [local explorer](#run-the-local-explorer) and CLI remain available for
development, imports and offline reports. Both use the same ECMWF IFS
data format as the hosted app. Each installation has its own storage.

See the [interactive MVP](docs/specs/interactive-climate-explorer-mvp-spec.md),
[acceptance record](docs/specs/interactive-climate-explorer-mvp-spec.md#acceptance-record)
and [earlier ERA5 pilot](docs/specs/european-climate-explorer-spec.md).
The [full product](docs/specs/interactive-climate-explorer-full-spec.md)
is a separate proposal.

## Deploy the web app and Open-Meteo

Copy `deploy/` to the Ubuntu server. Compose defaults to
`ghcr.io/ondrej-winter/sunward:latest`. Follow the [deployment guide](DEPLOY.md) to set the
hostname and existing IFS directory in `deploy/.env`. From `deploy/`,
`./start.sh` starts both services and `./refresh.sh` updates the archive
without restarting the explorer. An empty archive triggers a large IFS
sync. The explorer prepares GeoNames separately and fetches town weather
[on demand](#map-and-weather-access).

## Releases

Sunward ships as **one Linux amd64 image**. FastAPI serves the API and
the React files built by Vite. The private `web/` package has no separate
release or runtime. Open-Meteo uses its own pinned upstream image.

`pyproject.toml` owns the app version. Use `uv run sunward --version` to
check an installation. Run `make image` to build `sunward:v<version>`
locally and check the installed package version and browser assets offline.
CI also runs the CLI and imports the hosted app on native amd64. Docker
Desktop's x86 emulation on Apple silicon can crash when importing DuckDB.

The [GitHub Actions workflow](.github/workflows/ci_cd.yaml) runs Python,
web, Chromium, Compose and Docker checks on branch pushes, pull requests
and manual runs. Only a passing push still at the tip of `master` releases.
It checks the next patch image, uses `uv version --bump patch` to update
`pyproject.toml` and `uv.lock`, and pushes the verified tree as
`chore(release): v<version>` with an annotated tag in one Git operation.
Pull that commit before your next push. Actions needs permission to push
to `master`, create tags and write the repository's GHCR package.

The tagged commit builds `ghcr.io/ondrej-winter/sunward:v<version>` and
`:latest` with source, revision and version labels, provenance and an SBOM.
If publication fails after tagging, rerun the **failed jobs** on that run
before the next release. Older tags cannot replace a newer release.
Use the digest in the job summary for [manual deployment](DEPLOY.md#first-deployment).
When updating actions or base images, review and refresh their commit or
manifest pins and rerun the checks.

## Local setup

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository
root. Sunward requires Python 3.15 or newer. Development, CI and Docker use Python 3.15.

```sh
uv sync --locked --group dev
uv run sunward --help
uv run sunward --version
```

## Configuration

Set shared defaults in a UTF-8 `.env` in the working directory. For
example, to keep the catalogue and weather on another disk, set the cache path.

```dotenv
SUNWARD_CACHE_DIR="/Volumes/Weather/Sunward"
```

CLI flags override shell variables, which override the file. The Python
adapter also accepts field names such as `cache` and `port`, ignoring case. Changing a
path selects another location. Copy existing data with all writers stopped
to keep using it. See [the local example](.env.example), the
[settings reference](docs/configuration.md) and [hosted storage](DEPLOY.md#storage).

## Build the European catalogue

From the repository root, build the town list once. No weather is requested.

```sh
uv run sunward catalogue build
uv run sunward catalogue stats
```

The first build downloads [GeoNames](https://download.geonames.org/export/dump/)
`allCountries.zip` (about 423 MB on 2026-12-25) and `countryInfo.txt` (CC BY 4.0).
It streams the ZIP and records the UTC retrieval time as `downloaded_at`
in `scope.json`. For an offline build,
supply their directory with `--geonames DIR`. Add `--catalogue-date YYYY-MM-DD`
for a dated local snapshot.

Sunward selects every populated-place record (class `P`) in countries
GeoNames classifies as European, including France and Spain. There is no
population threshold. The list includes hamlets, neighbourhoods and historical
places, so the town count can exceed the number of municipalities.
Administrative features (class `A`) are kept separately for looking up
regions and municipalities. They never add weather requests.

Each place keeps its GeoNames ID. Sunward assigns its nearest native ECMWF
IFS centre if both are inside the archive and at most 9 km apart. After
country selection, prefetch groups places by **cell ID**, even across borders,
and requests only missing days for each cell. On 2026-12-25, 922,824 of
959,228 European places matched 93,620 distinct cells.

The build saves the inputs and five files under
`.sunward-cache/catalogue-europe/` and publishes them together.

| File | Contents |
| --- | --- |
| `evidence.csv` | All selected places with coordinates, source details, cell IDs, distances and match or exclusion reasons |
| `administrative.csv` | Administrative features with GeoNames IDs, names, coordinates and source details |
| `towns.csv` | Matched town shortlist |
| `cells.csv` | One row per matched grid cell, ready for `compare`, `compare-history` or `import-grid` |
| `scope.json` | Snapshot date, source hashes, matching rules, export checksums and counts |

Both detail files preserve [GeoNames fields](https://download.geonames.org/export/dump/readme.txt)
for country, feature code, admin codes 1–4, population, elevation, terrain
model height, timezone and modification date. Keep the codes as text to
preserve leading zeros. For example, look up an `ADM2` record by country,
admin1 and admin2 together.

### Refresh the European catalogue

Hosted startup and repeated builds reuse the saved catalogue. There is no
scheduled refresh. To update a local cache, stop the explorer, let any
prefetch finish and run

```sh
uv run sunward catalogue refresh
```

This downloads fresh `allCountries.zip` and `countryInfo.txt`.
Use the same `--cache-dir` as for exploration.
Sunward checks the new exports before replacing the catalogue and keeps
one previous full snapshot in `catalogue-europe-previous/`. A legacy
`cities500.zip` snapshot gets its own backup as described below.
Refresh leaves cached weather in place and requests no weather.
For the server, follow the [Compose procedure](DEPLOY.md#refresh-the-town-catalogue).

### Upgrade an existing catalogue

Repeated builds reuse the checked snapshot. To replace a `cities500.zip`
catalogue and keep the existing weather cache, run

```sh
uv run sunward catalogue build --upgrade
```

The upgrade builds the new files first and saves the previous catalogue in
`.sunward-cache/catalogue-europe-cities500/`. To roll back, stop Sunward,
move `catalogue-europe/` aside and rename the backup to `catalogue-europe/`.
For a separate snapshot, use a new `--cache-dir` for build, stats, prefetch
and explore. Keep the exports intact when making a shortlist.

Offline builds still accept `cities500.zip` when `allCountries.zip` is absent.
For a legacy snapshot with the former 25 km cutoff, a plain `catalogue build`
updates the cutoff offline only if all three legacy CSVs remain identical.

## Fetch weather later

`prefetch` checks the local cache offline by default. Start with one month
or preview the entire historical range. The default area covers the full
catalogue independently of saved explorer preferences. Repeat `--country`
to select a group of countries.

```sh
uv run sunward prefetch --month 2025-12 --country IT
uv run sunward prefetch --start 2017-01-01 --end 2025-12-31 --dry-run
```

Choose `--month YYYY-MM`, `--year YYYY` or an inclusive UTC date range.
The earliest date is 2017-01-01. The latest is yesterday UTC and archive
availability may lag. JSON reports cached and missing cell-days and the
request count before retries. Estimated bytes and seconds are ranges, or
`null` if any batch exceeds 31 days. The seconds estimate assumes serial
requests. Actual elapsed time depends on concurrency, Tuks and disk speed.

Only `--start-download` requests weather. For example, after checking the
first preview, download that Italian month with

```sh
uv run sunward prefetch --month 2025-12 --country IT --concurrency 8 --start-download
```

This uses the [explorer's Tuks archive and revision](#map-and-weather-access)
and defaults to dataset `ifs-europe`. Each request covers up to 20 cells and
366 days. The CLI allows up to eight simultaneous HTTP requests by default.
Set `--concurrency N` from 1 to 32 to adjust the limit. Use 1 for sequential
requests. A single writer publishes validated results and checkpoints.
The explorer keeps its existing limit of one request at a time.

For long downloads, let Sunward adjust the request limit as it runs.

```sh
uv run sunward prefetch --year 2025 --concurrency auto --start-download
```

Auto starts at 8 and adjusts between 1 and 32. When the writer spends
time waiting for weather, Sunward tries a higher limit. It reverts that
increase if saved cell-days per second improve by less than 5%. It also
reduces the limit when the writer rarely waits or the archive returns
retryable errors. Requests already in flight finish normally. Tuning
uses only the selected work and starts fresh on resume. The progress
line shows the current limit and the final download JSON includes
`concurrency_limit`.

Every five seconds, stderr shows the remaining cell-days, cumulative
attempts, recent speed and estimated time left (`HH:MM:SS`). The estimate
uses the last minute of saved cell-days, starting fresh on resume. It shows
`ETA pending` until the first write or after a minute without progress.
The final JSON adds the download state
and remaining cell-days to the original estimate. Exit code 0 means a
successful preview or complete coverage, 1 means an incomplete transfer,
and 2 indicates a command or input error.

Use Control-C to stop scheduling new requests. Wait for in-flight requests
and cache writes to finish, then repeat the command to resume. You can
change `--concurrency` when resuming the same selection.
To stop a download and forget its selection, run this in another terminal.

```sh
uv run sunward prefetch --cancel
```

The CLI and explorer share one download per dataset. Use the same
`--cache-dir` and `--dataset` if you changed them. Omit dates and countries.
Cancellation keeps published weather and needs no catalogue or network.
`cancelling` means the worker will finish in-flight requests and cache writes
before clearing its checkpoint. Wait for it to exit before starting another
selection. A stopped checkpoint is cleared immediately (`cancelled`).
`idle` means there was nothing to cancel. All three responses exit with
code 0. The original prefetch exits with code 1 when cancelled.
Rechecking coverage skips complete cell-days, including shared cells.

## Run the local explorer

Complete [local setup](#local-setup), [build the catalogue](#build-the-european-catalogue)
and install Node and npm (tested with Node 26 and npm 11). From the
repository root, run

```sh
make web
```

The target installs web dependencies on the first run and whenever
`package.json` or `package-lock.json` changes. It rebuilds the UI and starts
`uv run sunward explore` each time. Pass options with
`make web WEB_ARGS="--no-browser --port 8766"`.

The Python process opens the default browser at `http://127.0.0.1:8765`.
Open the printed URL yourself if needed. No separate Node or database
process is required. Stop with Control-C. Use `--no-browser` for manual
opening, `--port` for a fixed port from 1 through 65535 or `--assets` for a different
build directory. See `uv run sunward explore --help`.

### Choose a catalogue

Run [catalogue build](#build-the-european-catalogue) first. The explorer
automatically opens the built catalogue and `ifs-europe` dataset. A fresh
browser profile includes all supported countries. Existing saved exclusions
remain in effect. Use the same `--dataset` as prefetch if you chose a custom
name. Pass `--geonames DIR` to read raw GeoNames inputs directly for a
single run. The next launch uses the built catalogue again.

Without a built catalogue, the explorer defaults to the original
`ifs-europe-no-fr-es-december` dataset. Use `explore --december-study` to
select that historical setup explicitly. Its original files under
`.sunward-cache/discovery-europe-no-fr-es-december/` exclude France and
Spain, including islands. The December replay with raw inputs uses
`cities500.zip` and starts with those country exclusions in a fresh browser profile.
[Matching rules and attribution](docs/specs/european-climate-explorer-follow-on.md#matching-rules-for-a-selected-shortlist)

Start with **Find a town** and inspect Sanremo. **Stay and dates** previews
UTC dates. **Rules and preferences** separates mandatory requirements from
weighted preferences. **Search area** applies country choices to this search.
Exclusions take priority. **Save exclusions as defaults** affects future
searches. **Saved searches and favourites** stores applied settings and
town IDs. Reopening a search evaluates it against current observations.

Sunward uses `localStorage` in the current browser profile. Use the same
scheme, host and port to reopen your items. Other profiles and devices
start empty. Anyone using the same profile at that address can see your
items. Clearing site data removes them. If storage is blocked or full,
you can still search. Check for a save confirmation before leaving.

### Map and weather access

**Show map** loads geographic tiles directly in the browser. Zoom from
regional summaries to cells and towns. Panning leaves the search unchanged
until you apply the visible area. The map uses © [OpenStreetMap
contributors](https://www.openstreetmap.org/copyright) with normal browser
caching. Use interactive views only. Follow the [tile usage
policy](https://operations.osmfoundation.org/policies/tiles/). To change
provider, edit the HTTPS raster template, zoom limit and attribution links
in [map.json](web/public/map.json) and rebuild. If tiles fail, continue
with the list and use **Retry map** when connected.

The hosted explorer and [prefetch inside its container](DEPLOY.md#prefetch-weather)
reach Open-Meteo on the private Compose network.
Local `explore` and `prefetch` use `https://meteo.tuks.cz/v1/archive`
and need the public Tuks route for new downloads. Both routes share the
same cache identity (the Tuks URL, ECMWF IFS O1280 and revision
`tuks-ifs-observed-2026-12-17`). The CLI import setting
`OPEN_METEO_BASE_URL` does not override this binding. Select a separate
`--dataset` for a new cache if an existing source differs.
Town detail labels predicted matches
and uses any compatible independent checks in the dataset with the
`-town-verification` suffix.

**Opening a town can fetch weather.** Automatic retrieval is limited to
one contiguous gap in its cell within one calendar month of one year,
including any reference gaps. Other work needs a preview and **Start
download**. Narrow the area and dates first. **Check search coverage**
covers the applied area and reference, even if a name filters the list.
Each request covers up to 20 cells and 366 days. Check the estimated
transfer and time or decline and keep browsing.
[The cost check](docs/specs/interactive-climate-explorer-mvp-spec.md#automatic-retrieval-cost)
used one live cell-month. Larger estimates are approximate.

**Pause after this batch** keeps published days. On restart, interrupted
work waits for **Resume download**. A transient failure gets up to two
retries per request. Use **Retry weather** after reconnecting. Resume
rechecks coverage and skips completed work. If the source or scope changed,
forget the stopped download and check coverage again. A competing CLI
writer must finish before the explorer can take the same import lock.
If another explorer has changed the checkpoint, restart to load its
progress before resuming or forgetting a download. Published weather
remains in the cache. A failed checkpoint can leave more days on disk
than the last saved count shows.

See [local diagnostics](#local-diagnostics) to check where a search spent
time or what happened after a download started.

### Backup and rollback

- The server backup covers weather and the catalogue. Personal items stay
  in your browser. Older `workspace.sqlite3` files are left untouched.
  Sunward no longer reads them or imports their contents automatically.
  Keep a copy and use the previous version to review any records you want
  to recreate in your browser.
- Weather lives under `--cache-dir` or `SUNWARD_CACHE_DIR` (default
  `.sunward-cache/`). The default
  dataset with a built catalogue is `ifs-europe`. To clear only its weather,
  stop all writers and move its dataset directory, including
  `.explorer-job/`, to a backup location. Leave the discovery catalogue and
  independent checks in place. To locate that
  directory for any dataset, substitute its name below.

```sh
dataset=ifs-europe
printf '%s' "$dataset" | shasum -a 256
```

The first output field is the directory name under the cache root. To
restore, put the original directory back intact with writers stopped.
Reopen the same dataset with the [offline CLI](#compare-year-to-year-reliability-offline)
or restart the explorer. In-memory search results rebuild on demand.

### Verify the explorer

With the production build present, run the following in `web/`. Install
Chromium once. The default tests serve the app on port 18765 with a
temporary two-town cache, simulated tiles and a controlled weather archive.

```sh
npx playwright install chromium
npm run format:check
npm run typecheck
npm test
npm run e2e
```

For the optional real study checks, use the original December-only cache,
discovery inputs, Sanremo town verification and reliability export. For full
geography checks, set the test-only variable `SUNWARD_STUDY_GEONAMES` to
the absolute path of the pinned `cities500.zip` and `countryInfo.txt` directory.
From the repository root run

```sh
uv run pytest --no-cov tests/replay_december.py
(cd web && SUNWARD_STUDY=1 npm run e2e)
```

These checks block archive traffic. The separate opt-in
`uv run pytest --no-cov tests/recover_january.py` uses temporary copies of
the December data and simulated January observations. Allow several GB of
scratch space and time for two complete imports and a row comparison.
It makes no bulk requests to Tuks.

## Import and compare ECMWF IFS from 2017

Use the existing Tuks archive and import the shortlist and dates you need.
The CLI appends `/v1/archive` to `OPEN_METEO_BASE_URL`. To add towns or
dates, use the same endpoint, dataset and archive revision. Start a fresh
dataset when the endpoint or archive revision changes. Use `deploy/refresh.sh`
on Ubuntu when you need newer published IFS files.
[Deployment runbook](DEPLOY.md#refresh-the-archive)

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

To reproduce the earlier filtered study with the standalone probe, place the
[GeoNames inputs](docs/specs/european-climate-explorer-follow-on.md#candidate-town-coverage)
in `.tmp/geonames/` and export the candidate lists. That historical
scope excluded France and Spain, including their islands. Select the cells
for your area from `.tmp/ifs-candidate-cells.csv` before importing and use
the corresponding towns CSV for the shortlist.

```sh
uv run python scripts/probe_geonames_cells.py \
  .tmp/geonames/cities500.zip .tmp/geonames/countryInfo.txt --model ecmwf_ifs \
  --exclude-country FR --exclude-country ES --max-distance-km 25 \
  --cells-csv .tmp/ifs-candidate-cells.csv --towns-csv .tmp/ifs-candidate-towns.csv
```

For `compare`, `compare-history` and `shortlist-towns`, use separate files
for inputs and each CSV output. Input and output aliases, invalid settings
and file access errors produce a diagnostic on stderr and exit code 2.
An export can fail after console output or an earlier file was written.
Check the exit code before using the results and rerun after fixing the path.

## Export towns from ranked cells

Select a historical window, period and rank limit for the cached grid
ranking. The export includes ties at the limit and preserves distinct
towns that share a cell.

```sh
awk -F, 'NR == 1 || $1 == "sanremo" || $1 == "genoa"' examples/pilot.csv > .tmp/pilot-ifs-towns.csv
uv run sunward shortlist-towns .tmp/pilot-ifs-towns.csv .tmp/pilot-ifs-ranks.csv \
  --end-year 2025 --window-years 1 --period 12 --max-rank 2 --max-distance-km 9 \
  --csv .tmp/ranked-towns.csv --evidence .tmp/town-matches.csv
```

If you have a town comparison from the same endpoint and archive revision,
you can supply it with `--verify-with` to match returned cells and coverage.
The evidence CSV records the result for each candidate. The verification
dates and coverage counts must agree. For IFS, verification requires one
matching source and a matching nonempty archive revision.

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

## Local diagnostics

Set `SUNWARD_DIAGNOSTICS=1` for one run to get JSON lines on stderr.
Set `SUNWARD_DIAGNOSTICS=0` to override a persistent setting in `.env`.
CLI reports still go to stdout. Try an offline comparison, then use the optional `jq` filter to
watch download runs while using the explorer at `http://127.0.0.1:8765`.
The filter hides ordinary startup and error messages. Remove the pipe
and redirection to see them.

```sh
SUNWARD_DIAGNOSTICS=1 uv run sunward compare examples/pilot.csv --year 2024 --cache-dir .tmp/empty

SUNWARD_DIAGNOSTICS=1 uv run sunward explore --no-browser 2>&1 |
  jq --unbuffered -Rc 'fromjson? | select(.event == "sunward.download") | [.job_id, .operation, .outcome, .attempts, .retries, .remaining, .cause, .wait_ms]'
```

- **Downloads**. Match the job ID across start, resume and recovery.
  HTTP success acknowledges submission. Each `sunward.download` line
  reports one worker run. Attempts include retries. Counts for requests
  reset on resume. Written and remaining cell-days describe the whole
  job. Use the latest values. For `lock`, wait for the other writer.
  For `timeout` or `archive`, check connectivity and the archive response
  before retrying. For `publish` or `checkpoint`, check free space and
  write permissions, then recheck coverage. An `invalid` recovery can
  mean an unreadable journal (`checkpoint`) or incompatible cached data
  (`coverage`). Check the dataset before forgetting the stopped job and
  previewing again. Use the browser for live progress.
- **Searches**. Run the explorer without the filter. On `sunward.http`
  for results and town details, compare `elapsed_ms` through response
  headers with `wait_ms` for all publication lock acquisitions and
  `weather_ms` for a fresh scan. Downloads report their own lock wait.
  Allow concurrent work to finish if waits dominate. Repeating the same
  search can reuse a snapshot (`hit`). A `rebuild` can still reuse weather.
  A `degraded` status check means coverage could not be verified. Check
  the dataset binding and permissions before requesting weather. For
  HTTP 409, refresh stale results on `conflict`. On `failed`, check the
  named local dependency, such as `catalogue`, `binding` or `weather`.
- **Commands**. Check `sunward.command` for outcome, known exit code
  and total archive request time in milliseconds. Argument and settings
  errors occur before diagnostics start. Consult the report for incomplete
  locations. For `import-grid`, compare `expected_cells`
  with `complete_cells`, which includes `cached_cells` skipped at startup.
  Interrupted counts cover finished tiles. Repeat the same import to
  recheck any writes in the interrupted tile. On a `lock` conflict, wait
  for the other writer. On `binding` rejection, check the dataset, model,
  endpoint and archive revision. The explorer command ends at server exit.

Sunward sends these records only to local stderr. It provides no storage,
rotation or delivery guarantee. A blocked pipe can slow the process.
Forced exits or write failures can leave gaps. Other stderr messages may
include paths and input values. Keep captures private and discard them
after diagnosis. For a recurring problem, give the maintainer the version,
operation, outcome, cause and counts after reviewing them for sensitive
details. See the [event definitions and verification](docs/audits/2026-12-24-observability.md).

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
`src/sunward/adapters/inbound/web` serves the browser and same-origin API.
`src/sunward/features` holds feature slices, each with its own domain,
application use cases and ports, and adapters. Shared domain concepts and
dependency wiring belong in `shared_kernel` and `bootstrap`, respectively.
The [explorer download policy](src/sunward/features/explorer/domain/downloads.py)
defines approved cell-days, automatic retrieval and resume limits. The
explorer worker rechecks that policy under the climate cache's writer lock.
Its journal records progress separately from the published Parquet files.
