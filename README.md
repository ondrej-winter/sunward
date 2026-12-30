# Sunward

Sunward compares historical weather across European towns. [Deploy the
web app](DEPLOY.md) once, then open its HTTPS address in any browser.
The server builds the European catalogue and caches weather. **Anyone
with access can start downloads without signing in.** Each browser keeps
its own searches, favourites and country defaults. It needs no installation
or weather files.

For development, imports and offline reports, use the [local explorer](#run-the-local-explorer)
or CLI. Each installation stores its own data in the same ECMWF IFS format.

See the [interactive MVP](docs/specs/interactive-climate-explorer-mvp-spec.md),
[acceptance record](docs/specs/interactive-climate-explorer-mvp-spec.md#acceptance-record)
and [earlier ERA5 pilot](docs/specs/european-climate-explorer-spec.md).
The [full product](docs/specs/interactive-climate-explorer-full-spec.md)
remains a proposal.

## Deploy the web app and Open-Meteo

Copy `deploy/` to Ubuntu. Follow the [deployment guide](DEPLOY.md) to set
the hostname and existing IFS directory in `deploy/.env`. Compose defaults
to `ghcr.io/ondrej-winter/sunward:latest`.

From `deploy/`, run `./start.sh` to start both services. **An empty archive
triggers a large IFS sync.** The explorer prepares GeoNames separately
and fetches weather [on demand](#map-and-weather-access). Use `./refresh.sh`
to update the archive without restarting the explorer.

## Releases

**One Linux amd64 image** runs FastAPI and serves the API and Vite-built
React files. The private `web/` package has no separate release or runtime.
Open-Meteo uses its own pinned upstream image.

- **Build.** `pyproject.toml` owns the version. Check it with
  `uv run sunward --version`. Run `make image` to build `sunward:v<version>`
  locally and verify the installed version and browser assets offline.
  CI also runs the CLI and imports the hosted app on native amd64. Docker
  Desktop's x86 emulation on Apple silicon can crash on DuckDB import.
- **Verify.** [GitHub Actions](.github/workflows/ci_cd.yaml) checks Python,
  web, Chromium, Compose and Docker on branch pushes, pull requests and
  manual runs. Review and refresh commit or manifest pins when updating
  actions or base images, then rerun checks.
- **Release.** Only a passing push still at the tip of `master` qualifies.
  Actions verifies the next patch image, runs `uv version --bump patch`
  to update `pyproject.toml` and `uv.lock`, then atomically pushes
  `chore(release): v<version>` and an annotated tag for the verified tree.
  Pull that commit before pushing again. Actions needs permission to push
  to `master`, create tags and write the repository's GHCR package.
- **Publish.** The tagged commit builds `ghcr.io/ondrej-winter/sunward:v<version>`
  and `:latest` with source, revision and version labels, provenance and an
  SBOM. Use the job summary digest for [manual deployment](DEPLOY.md#first-deployment).
  If publication fails after tagging, rerun the **failed jobs** on that run
  before the next release. Older tags cannot replace newer releases.

## Local setup

Install [uv](https://docs.astral.sh/uv/) and work from the repository root.
Sunward requires Python 3.15 or newer. Development, CI and Docker use 3.15.

```sh
uv sync --locked --group dev
uv run sunward --help
uv run sunward --version
```

## Configuration

Set shared defaults in a UTF-8 `.env` in the working directory. To store
the catalogue and weather on another disk, set the cache path.

```dotenv
SUNWARD_CACHE_DIR="/Volumes/Weather/Sunward"
```

CLI flags override shell variables, which override the file. Python also
accepts field names such as `cache` and `port`, ignoring case. To keep
existing data when changing paths, stop all writers and copy it first.
See the [local example](.env.example), [settings reference](docs/configuration.md)
and [hosted storage](DEPLOY.md#storage).

## Build the European catalogue

Build the town list once from the repository root. This requests no weather.

```sh
uv run sunward catalogue build
uv run sunward catalogue stats
```

The first build streams [GeoNames](https://download.geonames.org/export/dump/)
`allCountries.zip` (about 423 MB on 2026-12-25) and downloads
`countryInfo.txt` (CC BY 4.0). It records UTC retrieval time as
`downloaded_at` in `scope.json`. For an offline build, pass `--geonames DIR`
with both files. Use `--catalogue-date YYYY-MM-DD` to date a local snapshot.

- **Places.** Keep every populated place (class `P`) in countries GeoNames
  lists as European, including France and Spain. No population minimum
  applies. Hamlets, neighbourhoods and historical places can push the
  count above the number of municipalities. Class `A` records support
  region and municipality lookup only. They add no weather requests.
- **Weather cells.** Each place keeps its GeoNames ID. Sunward assigns
  the nearest native ECMWF IFS centre if both points lie inside the archive
  and at most 9 km apart. After country selection, prefetch groups places
  by **cell ID** across borders and requests only missing days. On
  2026-12-25, 922,824 of 959,228 European places matched 93,620 cells.

The build publishes the inputs and five files together under
`.sunward-cache/catalogue-europe/`.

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

Hosted startup and repeat builds reuse the catalogue. Refresh is manual.
For a local refresh, stop the explorer and let prefetch finish. Then run

```sh
uv run sunward catalogue refresh
```

Use the explorer's `--cache-dir`. Refresh downloads `allCountries.zip` and
`countryInfo.txt`, validates the exports before replacement and keeps one
full backup in `catalogue-europe-previous/`. Legacy `cities500.zip` gets a
separate backup. Refresh neither changes nor downloads weather. For hosted
use, follow the [Compose procedure](DEPLOY.md#refresh-the-town-catalogue).

### Upgrade an existing catalogue

To replace a checked `cities500.zip` snapshot while keeping cached weather, run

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

`prefetch` previews local coverage offline by default. It covers the whole
catalogue independently of explorer preferences. Repeat `--country` to
narrow the area. Preview one month or the full historical range.

```sh
uv run sunward prefetch --month 2025-12 --country IT
uv run sunward prefetch --start 2017-01-01 --end 2025-12-31 --dry-run
```

Choose `--month YYYY-MM`, `--year YYYY` or an inclusive UTC range from
2017-01-01 through yesterday UTC. Archive availability may lag.

The JSON counts cached and missing cell-days and requests before retries.
Byte and time ranges are `null` if any batch exceeds 31 days. Time assumes
serial requests. Actual duration depends on concurrency, Tuks and disk speed.

Only `--start-download` fetches weather. After reviewing the first preview,
download that month for Italy.

```sh
uv run sunward prefetch --month 2025-12 --country IT --concurrency 8 --start-download
```

Prefetch uses the [explorer's Tuks archive and revision](#map-and-weather-access)
and defaults to `ifs-europe`. Each request covers up to 20 cells and 366 days.
The CLI allows up to eight concurrent requests by default. Set `--concurrency N`
from 1 (serial) to 32. One writer publishes validated results and checkpoints.
The explorer sends one request at a time.

For long downloads, let Sunward adjust concurrency.

```sh
uv run sunward prefetch --year 2025 --concurrency auto --start-download
```

**Auto** starts at 8 and stays within 1–32. If the writer waits for weather,
Sunward tries a higher limit and reverts it if saved cell-days per second
improve by less than 5%. It lowers the limit when the writer rarely waits
or the archive returns retryable errors. In-flight requests finish normally.
Tuning uses only the selected work and resets on resume. Progress shows the
current limit. Final download JSON includes `concurrency_limit`.

**Progress** appears on stderr every five seconds with remaining cell-days,
cumulative attempts, recent speed and time left (`HH:MM:SS`). The estimate
uses the last minute of writes since start or resume. `ETA pending` means
no writes yet or none in the past minute. Final JSON adds state and remaining
cell-days to the estimate. Exit codes are 0 for successful preview or complete
coverage, 1 for incomplete transfer and 2 for command or input errors.

**Stop and resume.** Control-C stops scheduling. Wait for in-flight requests
and writes, then repeat the same selection. You may change `--concurrency`.
To cancel and forget the selection, run this in another terminal.

```sh
uv run sunward prefetch --cancel
```

The CLI and explorer share one download per dataset. Match any custom
`--cache-dir` and `--dataset`. Omit dates and countries. Cancellation
needs neither catalogue nor network and keeps published weather. Coverage
checks skip complete cell-days, including shared cells.

| Response | What happens |
| --- | --- |
| `cancelling` | The worker finishes pending requests and writes, then clears its checkpoint. Wait for exit before starting another selection. |
| `cancelled` | Sunward immediately clears the stopped checkpoint. |
| `idle` | Nothing to cancel. |

All three responses exit with code 0. Cancelled prefetch exits with code 1.

## Run the local explorer

Complete [local setup](#local-setup), [build the catalogue](#build-the-european-catalogue)
and install Node and npm (tested with Node 26 and npm 11). From the
repository root, run

```sh
make web
```

`make web` installs web dependencies on first use and after `package.json` or
`package-lock.json` changes. Each run rebuilds the UI and starts
`uv run sunward explore`. Pass options with
`make web WEB_ARGS="--no-browser --port 8766"`.

Python opens `http://127.0.0.1:8765` in the default browser. If needed,
open the printed URL yourself. No separate Node or database process is required.
Stop with Control-C. Use `--no-browser` for manual launch, `--port` for a
fixed port (1–65535) or `--assets` for another build directory.
See `uv run sunward explore --help`.

### Choose a catalogue

- **Europe.** After [catalogue build](#build-the-european-catalogue), the
  explorer opens that catalogue and `ifs-europe`. Fresh profiles include
  all supported countries. Saved exclusions persist. Match any custom
  prefetch `--dataset`. Pass `--geonames DIR` to use raw inputs for one
  launch, then return to the built catalogue.
- **December study.** Without a built catalogue, the dataset defaults to
  `ifs-europe-no-fr-es-december`. Select the historical setup explicitly
  with `explore --december-study`. The original files in
  `.sunward-cache/discovery-europe-no-fr-es-december/` exclude France and
  Spain, including islands. Raw replay uses `cities500.zip` and starts
  fresh profiles with those exclusions. See [matching rules and attribution](docs/specs/european-climate-explorer-follow-on.md#matching-rules-for-a-selected-shortlist).

### Search and save

1. Open Sanremo with **Find a town**. Preview UTC dates in **Stay and dates**.
2. Set mandatory conditions and weighted preferences in **Rules and preferences**.
3. Choose countries in **Search area**. Exclusions take priority for this
   search. **Save exclusions as defaults** applies them to future searches.
4. Use **Saved searches and favourites** to save applied settings and town
   IDs. Reopening evaluates the search against current observations.

Sunward stores items in `localStorage`. Anyone using the same profile,
scheme, host and port can see them. Other profiles and devices start empty.
Clearing site data deletes them. If storage is blocked or full, search
still works. Check for save confirmation before leaving.

### Map and weather access

**Show map** loads tiles directly in the browser. Zoom from regions to
cells and towns. Panning changes the search only when you apply the visible
area. The map uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
tiles with normal browser caching. Use interactive views only. Follow the [tile usage
policy](https://operations.osmfoundation.org/policies/tiles/). To switch
providers, edit the HTTPS raster template, zoom limit and attribution links
in [map.json](web/public/map.json) and rebuild. If tiles fail, use the list
and select **Retry map** after reconnecting.

**Weather source.** The hosted explorer and [container prefetch](DEPLOY.md#prefetch-weather)
reach Open-Meteo through Compose. Local `explore` and default `prefetch`
need the public Tuks route for new downloads. Both routes share one cache
identity (`https://meteo.tuks.cz/v1/archive`, ECMWF IFS O1280, revision
`tuks-ifs-observed-2026-12-17`). The CLI import setting `OPEN_METEO_BASE_URL`
cannot override it. Use a separate `--dataset` for a different source.
Town details label predicted matches and use compatible independent checks
from the dataset with the `-town-verification` suffix.

**Opening a town can fetch weather.** Automatic retrieval covers one
contiguous gap in that cell within one calendar month of one year,
including reference gaps. Other work requires a preview and **Start
download**. Narrow the area and dates first. **Check search coverage**
includes the whole applied area and reference even when filtering by name.
Each request covers up to 20 cells and 366 days. Review transfer and time
estimates or decline and keep browsing. [The cost check](docs/specs/interactive-climate-explorer-mvp-spec.md#automatic-retrieval-cost)
measured one live cell-month. Larger estimates are approximate.

**Recovery.** Published days stay cached. Resume rechecks coverage and
skips completed work.

| Situation | Action |
| --- | --- |
| Pause or interruption | Use **Pause after this batch**. After restart, select **Resume download**. |
| Transient failure | Each request gets up to two retries. After reconnecting, select **Retry weather**. |
| Source or scope changed | Forget the stopped download and check coverage again. |
| CLI holds the import lock | Wait for that writer to finish. |
| Another explorer changed the checkpoint | Restart to load its progress before resuming or forgetting the job. |
| Checkpoint failed | Recheck coverage. The cache may hold more days than the saved count shows. |

Use [local diagnostics](#local-diagnostics) to investigate slow searches
and download outcomes.

### Backup and rollback

Server backups cover the catalogue and weather. Personal items stay in
your browser. Sunward leaves old `workspace.sqlite3` files untouched and
ignores their contents. Keep a copy and use the previous version to review
items you want to recreate.

To clear weather for one dataset, stop all writers and move its directory,
including `.explorer-job/`, to a backup. Leave the discovery catalogue and
independent checks in place. Look under `--cache-dir` or `SUNWARD_CACHE_DIR`
(default `.sunward-cache/`). Substitute your dataset name below. A built
catalogue defaults to `ifs-europe`.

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

Optional study checks need the original December-only cache, discovery
inputs, Sanremo verification and reliability export. For full geography,
set test-only `SUNWARD_STUDY_GEONAMES` to the absolute directory containing
the pinned `cities500.zip` and `countryInfo.txt`. From the repository root run

```sh
uv run pytest --no-cov tests/replay_december.py
(cd web && SUNWARD_STUDY=1 npm run e2e)
```

These checks block archive traffic. The optional
`uv run pytest --no-cov tests/recover_january.py` uses temporary December
copies and simulated January data. Allow several GB of scratch space and
time for two imports and a row comparison. It sends no bulk requests to Tuks.

## Import and compare ECMWF IFS from 2017

Import only the towns and dates you need from Tuks. The CLI appends
`/v1/archive` to `OPEN_METEO_BASE_URL`. For newer published IFS files,
run `deploy/refresh.sh` on Ubuntu as described in the [deployment runbook](DEPLOY.md#refresh-the-archive).

- Add towns or dates with the same endpoint, dataset and archive revision.
  Start a new dataset if the endpoint or revision changes.
- Keep requested coordinates stable per location ID across imports and
  comparisons. For a move, use a new ID or dataset. If a cache already
  mixes coordinates under one ID, reimport that location into a new dataset.

This example imports one year for the input CSV. Keep Sanremo in the
comparison CSV to show it as the reference.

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

Rank by mean pleasant days per December. Defaults require sunshine for
at least 50% of daylight, precipitation under 1 mm and a high of at least
15 °C. Compare minimum, median and population standard deviation. The CSV
lists annual totals for the selected metric and all years tied for minimum.

Gloomy runs count consecutive days with under one hour of sunshine.
They reset each period and use a separate sample with complete sunshine
data. The CSV gives each year's longest run. Choose `01` through `12` or
`winter` (December–February, labelled by January year). Each statistic
uses complete periods only. Partial samples show counts. An incomplete
ranking metric gets no rank. See [reliability rules](docs/specs/european-climate-explorer-follow-on.md#year-to-year-reliability).

## Import a bounded IFS tile

Supply native O1280 centres for the area in a CSV. This example ranks two
cells for one year. Reuse the dataset and revision to add cells or years.
`import-grid` skips cells already complete for the period. `--progress`
sends status to stderr and keeps the JSON summary on stdout.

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

The diagnostic checks Sanremo on December 29–31, 2025. Choose other UTC
dates with `--start` and `--end`. Diagnostics and imports exit 0 for
complete coverage or 1 for gaps or request failures, reporting coverage
or errors per affected location.

Imports write Parquet under the ignored `.sunward-cache/` directory.
Use matching `--dataset` and `--cache-dir` on import and comparison
(defaults `pilot` and `.sunward-cache/`).

- **Interrupted import.** Successful locations remain available. Reruns
  merge days by dataset and location ID.
- **Matching provenance.** Missing incoming values leave validated
  observations intact. The summary describes incoming coverage.
- **Conflicting overlap.** `provenance_conflict` leaves the published
  location intact. Retry with the original source and coordinates or
  choose a new dataset.

Compare December and export CSV offline.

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

For IFS, use the [IFS discovery workflow](#import-a-bounded-ifs-tile).
To replay ERA5 after diagnostics pass, supply exact centres and native
cell IDs in a shortlist CSV. Use a separate cell dataset. The archive
revision identifies the endpoint snapshot. Reuse both dataset and revision
to resume. Each request covers up to 20 cells. Select at most 366 days.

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

Set `SUNWARD_DIAGNOSTICS=1` for JSON lines on stderr or
`SUNWARD_DIAGNOSTICS=0` to override `.env`. CLI reports stay on stdout.
Try the offline comparison, then optionally filter downloads with `jq`
while exploring `http://127.0.0.1:8765`. Remove the pipe and redirection
to see ordinary startup and error messages.

```sh
SUNWARD_DIAGNOSTICS=1 uv run sunward compare examples/pilot.csv --year 2024 --cache-dir .tmp/empty

SUNWARD_DIAGNOSTICS=1 uv run sunward explore --no-browser 2>&1 |
  jq --unbuffered -Rc 'fromjson? | select(.event == "sunward.download") | [.job_id, .operation, .outcome, .attempts, .retries, .remaining, .cause, .wait_ms]'
```

**Downloads.** Follow the job ID across start, resume and recovery.
HTTP success confirms submission. Each `sunward.download` event covers
one worker run. Attempts include retries and reset on resume. Use the
latest written and remaining cell-days for the whole job. Check live
progress in the browser.

| Cause or outcome | Action |
| --- | --- |
| `lock` | Wait for the other writer. |
| `timeout` or `archive` | Check connectivity and archive response before retrying. |
| `publish` or `checkpoint` | Check space and write permissions, then recheck coverage. |
| `invalid` recovery | Check for an unreadable journal (`checkpoint`) or incompatible cache (`coverage`) before forgetting the job and previewing again. |

**Searches.** Remove the filter. For results and town details, compare
`sunward.http` timings through response headers (`elapsed_ms`), across
all publication lock acquisitions (`wait_ms`) and for fresh scans
(`weather_ms`). Downloads report lock waits separately. If waits dominate,
let concurrent work finish. Repeat searches may reuse a snapshot (`hit`).
A `rebuild` can still reuse weather.

- `degraded` means coverage is uncertain. Check dataset binding and
  permissions before requesting weather.
- For HTTP 409, refresh stale results on `conflict`. On `failed`, check
  the named dependency (`catalogue`, `binding` or `weather`).

**Commands.** `sunward.command` reports outcome, exit code when known
and total archive request time in milliseconds. Argument and settings
errors precede diagnostics. The explorer command ends when the server exits.
Consult the report for incomplete locations.

- For `import-grid`, compare `expected_cells` with `complete_cells`, including
  `cached_cells` skipped at startup. Interrupted counts cover finished tiles.
  Repeat the import to check writes in the interrupted tile.
- On `lock`, wait for the other writer. On `binding`, check dataset, model,
  endpoint and archive revision.

Sunward writes only to local stderr, with no storage, rotation or delivery
guarantee. Blocked pipes can slow it. Forced exits or write failures can
leave gaps. Other stderr messages may reveal paths and inputs. Keep captures
private and discard them after diagnosis. For recurring issues, review the
version, operation, outcome, cause and counts for sensitive details before
sharing them with the maintainer. See the [diagnostic event reference](docs/configuration.md#diagnostic-events).

## Verification

From the repository root, test CLI import, offline reports and CSV exports
with a temporary cache, shortlist and controlled synthetic weather.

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
