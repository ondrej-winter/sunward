# Deploy Sunward

Run the explorer and Open-Meteo IFS API on one Ubuntu amd64 host in
[one Compose project](deploy/compose.yaml). Use Docker with the Compose
plugin and Traefik's existing `edge` network, `websecure` entrypoint and
`letsencrypt` resolver. Point a dedicated DNS name at the host and preserve
the Host header.

**No login is required.** Anyone who can reach the explorer can view shared
weather and control downloads. For private access, restrict the route in
Traefik or on the network.

| Service | Storage | Access |
| --- | --- | --- |
| `explorer` | `sunward-web_data` at `/data` for the catalogue and weather cache | HTTPS via Traefik, internal port 8765 |
| `open-meteo` | Host IFS directory mounted read-only at `/app/data` | Docker alias `ifs-archive:8080`, host loopback by default |
| `open-meteo-bootstrap` | Same IFS directory, writable as `999:999` | One-off sync job only |

## First deployment

Choose a published image or build locally on the server.

**Published image.** Copy `deploy/`, including `.env.example` and both
executable scripts. Run `cd sunward/deploy` and `cp -n .env.example .env`.
With `SUNWARD_VERSION=latest` or no version, `./start.sh` pulls
`ghcr.io/ondrej-winter/sunward:latest`. To pin a [release](README.md#releases),
set `SUNWARD_VERSION=v0.1.1`, for example, or copy the tag and digest
assignment from the publish job summary. Replace legacy `SUNWARD_IMAGE`
with `SUNWARD_VERSION` before upgrading to keep a pin.

For a private package, run `docker login ghcr.io` as the Compose user
with package read access. A failed pull stops startup.

**Source build.** Run `make deploy-bundle` in the development checkout.
Transfer `.tmp/sunward-web.tar.gz` to the server. It excludes live settings,
credentials, weather and installed dependencies. Extract the whole bundle
because the build needs the parent of `deploy/`. Set `SUNWARD_VERSION=local`
in `deploy/.env` after extraction.

```sh
mkdir -p sunward
tar -xzf sunward-web.tar.gz -C sunward
cd sunward/deploy
cp -n .env.example .env
```

For either method, edit `deploy/.env` using the [example settings](deploy/.env.example).
Use uppercase Compose names. Shell values override the UTF-8 file. The
image validates explorer settings with `pydantic-settings` on startup.

- `SUNWARD_HOST` must be the explorer's bare lowercase DNS name.
- `OPEN_METEO_DATA_DIR` must be the **absolute path** to the existing IFS
  directory containing `ecmwf_ifs/` or a dedicated new directory on the
  archive disk. Check the mount first. **A failed historical inventory
  check triggers a large regional sync at startup.**
- For local explorer and `prefetch` access via Tuks, set `OPEN_METEO_PUBLIC=true`
  and keep `OPEN_METEO_PUBLIC_HOST=meteo.tuks.cz`. Traefik exposes only
  `/v1/archive`. Leave public access disabled for hosted-only use. The
  hosted app uses Docker DNS. Both services also join `edge`, where other
  containers can reach the API directly.
- Optionally set `SUNWARD_DIAGNOSTICS=1` for JSON summaries in explorer
  logs. See the [settings reference](docs/configuration.md).

### Moving from separate deployments

1. Extract into a fresh directory. Copy the old web hostname and diagnostics
   setting into the new `.env`. Reuse the archive path, host binding and port.
   Keep the IFS files and existing `sunward-web` project volume in place.
   Skip import when reusing the volume. Keep old configurations and a backup
   for rollback.
2. Finish any sync, pause downloads and stop both old services from their
   original directories. Disable the old Open-Meteo schedule or redirect it
   to `deploy/refresh.sh`. Avoid two APIs on one host port or two writers
   on one archive.

### Start both services

Run all server commands below from `deploy/`. To seed a fresh explorer
volume from a Mac, do the [optional import](#optional-import) first.

```sh
docker network inspect edge >/dev/null
docker compose config --quiet
./start.sh
docker compose ps
```

`./start.sh` creates the archive directory if needed. It checks historical
files through the last complete UTC year and reuses a complete archive.
A failed inventory check triggers sync before either service starts.
Allow time for the first sync. Check [disk usage and the API](#verify-the-archive)
before relying on fresh weather.

First launch downloads GeoNames (about 423 MB in December 2026) and builds
the catalogue before serving requests. Later starts check and reuse stored
exports. Watch `docker compose logs -f explorer` in a second shell.
If setup fails, check access to `download.geonames.org`. Restore a damaged
catalogue from backup.

Open the configured HTTPS address. The explorer should load directly.
The health check expects HTTP 200 from `GET /` and checks neither archive
nor map provider.

## Storage

| Location | What to keep there |
| --- | --- |
| Host | Leave `SUNWARD_DATA_DIR` unset to reuse `sunward-web_data`. For a bind mount, set an absolute path in `deploy/.env` to a dedicated directory writable by `10001:10001`. Keep the IFS archive separate. |
| Container | Keep `SUNWARD_CACHE_DIR` under `/data` for persistence. It defaults to `/data/cache`. |
| Browser | `localStorage` holds saved searches, favourites and default exclusions. They survive upgrades at the same address. Each profile, device, host, scheme or port has separate storage. Clearing site data deletes these items. Server backups cannot restore them. |

For a fresh bind mount, run `sudo install -d -m 0700 -o 10001 -g 10001 /srv/sunward`
and set `SUNWARD_DATA_DIR=/srv/sunward`. Changing paths leaves files behind.
To migrate, stop the explorer, back up the original data and restore to the
new path before startup.

## Everyday use

Open a town for a missing month to test internal weather access. Save a
favourite and reload to check browser storage. For larger searches, select
**Check search coverage**, review the estimate and choose **Start download**.
Downloads continue on the server after tab closure. Published days remain
reusable. After interruption, select **Resume download**. See [weather controls](README.md#map-and-weather-access).

Unsaved changes stay in the tab. The browser requests map tiles directly.
During archive outages, cached weather remains available while Sunward is
reachable. Monitor disk usage as coverage grows.

## Prefetch weather

The image sets `SUNWARD_PREFETCH_ROUTE=internal`. The CLI shares the
explorer's Docker address even with the public Open-Meteo route disabled.
Preview missing weather before starting.

```sh
docker compose exec explorer sunward prefetch --year 2025 --dry-run
docker compose exec explorer sunward prefetch --year 2025 --concurrency auto --start-download
```

In the container console omit `docker compose exec explorer`. The
[auto setting](README.md#fetch-weather-later) adjusts between 1 and 32
requests. Without `--concurrency` the limit stays at 8. After interruption
or upgrade, wait for the previous writer to exit and repeat the selection.
JSON `source` stays the public Tuks URL to preserve checkpoints and cached days.

To cancel CLI or explorer work while keeping cached days, run this from
a second terminal in `deploy/`.

```sh
docker compose exec explorer sunward prefetch --cancel
```

If the response says `cancelling`, wait for in-flight work to finish before
starting another download. A paused checkpoint is cleared immediately.
This command leaves the Open-Meteo archive sync alone.

## Refresh the town catalogue

GeoNames refresh is manual. Let active downloads finish, then update the
persistent cache from `deploy/`.

```sh
docker compose stop explorer
docker compose run --rm -T explorer sunward catalogue refresh
docker compose start explorer
```

Refresh downloads `allCountries.zip` and `countryInfo.txt` and records UTC
retrieval time in `catalogue-europe/scope.json`. Allow space for the new
build, current catalogue and any backup. Open-Meteo stays up. Cached
weather remains available after restart.

- **Download or validation failed.** Restart to use the existing catalogue.
- **Roll back a successful refresh.** Under `SUNWARD_CACHE_DIR`, the previous
  full snapshot is `catalogue-europe-previous/`. Stop the explorer, move
  `catalogue-europe/` aside, rename the backup to `catalogue-europe/` and restart.

## Refresh the archive

Run `./refresh.sh` to sync newer files while the explorer stays up. Only
after sync and historical checks pass does it recreate the API with the
same read-only mount. Rerun after interruption. Docker crash recovery uses
files already on disk.

Sync covers Open-Meteo's 9 km ECMWF IFS archive from January 2017 through
the current UTC year, within 27°–82° N and 32° W–60° E. It fetches hourly
temperature, precipitation and direct radiation plus static files, reusing
downloads on later runs. See [Open-Meteo Open Data](https://github.com/open-meteo/open-data).
For sync alone, `./start.sh --sync sample` fetches 2017 and
`./start.sh --sync full` fetches the full archive. Neither starts the services.

Measure the first regional sync against free disk space. Overall progress
counts whole source objects. `Downloaded bbox` shows bytes transferred,
including merged gaps discarded on write. Unsupported layouts can require
whole objects. Check installed size on the archive filesystem. See the
[pinned regional sync implementation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Commands/SyncCommand.swift).

## Verify the archive

Use these checks for troubleshooting or to measure Ubuntu disk usage.

```sh
docker ps --filter label=com.docker.compose.project=sunward-web \
  --filter label=com.docker.compose.service=open-meteo-bootstrap
api_id=$(docker compose ps -q open-meteo)
docker inspect --format '{{.Config.Image}} started {{.State.StartedAt}}{{range .Mounts}}{{if eq .Destination "/app/data"}}{{printf "\n%s -> %s writable=%t" .Source .Destination .RW}}{{end}}{{end}}' "$api_id"
```

An empty bootstrap listing alone cannot confirm success. Check the refresh
exit status. Expect the IFS mount at `/app/data` with `writable=false`.

After success, set `archive_dir` to the mounted source and record installed
size, free space and inventory. This example uses the Tuks path.

```sh
archive_dir=/home/ondrej/no-backup-data/open-meteo/data-ifs-europe-2017-v1
sudo du -sh "$archive_dir"
df -h "$archive_dir"
sudo find "$archive_dir/ecmwf_ifs" -maxdepth 2 -type f -name '*.om' -print | sort > ifs-inventory.txt
```

The default endpoint is bound to Ubuntu's loopback interface. From
another machine, forward it with
`ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 user@ubuntu-host`.
Use `http://127.0.0.1:8080` for that tunnel or `https://meteo.tuks.cz` when
the public Tuks route is enabled. For the client checks, shortlist import
and offline comparison, see
[Import and compare ECMWF IFS from 2017](README.md#import-and-compare-ecmwf-ifs-from-2017).

From the development checkout, compare a completed UTC day on the upstream
archive and the SSH tunnel. Both diagnostics should show six fields with
complete coverage.

```sh
recent_date=2026-12-15
OPEN_METEO_BASE_URL=https://archive-api.open-meteo.com \
  uv run sunward diagnose --model ecmwf_ifs --start "$recent_date" --end "$recent_date"
OPEN_METEO_BASE_URL=http://127.0.0.1:8080 \
  uv run sunward diagnose --model ecmwf_ifs --start "$recent_date" --end "$recent_date"
```

## Optional import

Skip for an empty start. To copy a Mac catalogue, weather and paused
progress, stop local writers and package the cache from the checkout.

```sh
mkdir -p .tmp
COPYFILE_DISABLE=1 tar -cf .tmp/sunward-cache.tar -C .sunward-cache .
```

Transfer that private archive to the server. From the server's `deploy/`
directory, run the following against a **fresh** volume. The directory
creation prevents merging with an existing cache. Keep the original until
you have checked the hosted results.

```sh
# For SUNWARD_VERSION=local, use "docker build -f Dockerfile -t ghcr.io/ondrej-winter/sunward:local .." instead.
docker compose pull explorer
docker compose run --rm -T explorer sh -ec 'mkdir -p "$(dirname "$SUNWARD_CACHE_DIR")" && mkdir "$SUNWARD_CACHE_DIR" && tar -C "$SUNWARD_CACHE_DIR" -xf -' < sunward-cache.tar
```

The hosted explorer uses `catalogue-europe` and dataset `ifs-europe`.
A paused checkpoint stays paused. Continue with [startup](#start-both-services).
Check a known town and any paused job in the browser. The installations
are independent after this copy.

## Update and back up

- **Legacy installs.** Retain `workspace.sqlite3` for reference and recreate
  desired items in the browser. Remove `SUNWARD_WORKSPACE_DIR` from old
  deployment files. The explorer ignores both the database and any legacy
  `/data/password`, leaving them intact. Update the Compose health check and
  image together when retiring login.
- **Prepare.** Finish downloads, back up data and keep the deployment files
  and image digest. With `latest`, record the running digest before pulling.
- **Upgrade.** For pinned releases update deployment files and `SUNWARD_VERSION`
  together, preserving other settings. For source builds unpack the new
  bundle in place. Run `./start.sh` from `deploy/`. Keep one replica, the
  project name and the volume. Avoid `down -v`, which deletes the data.
- **Verify.** Check `docker compose exec -T explorer sunward --version`,
  health, page load and a known town's weather.
- **Roll back.** Restore the previous deployment files and set `SUNWARD_VERSION`
  to the prior tag or restore the previous source bundle. If storage format
  changed, restore the matching data backup before running `./start.sh` and
  repeating the checks.

For a consistent backup, stop the app and copy the volume. Keep a private
copy off-server. It contains the catalogue, weather and any old password
file. Back up the IFS bind mount separately or rebuild it by syncing.

```sh
umask 077
docker compose stop explorer
docker compose run --rm -T explorer tar -C /data -cf - . > "sunward-$(date -u +%Y%m%dT%H%M%SZ).tar"
docker compose start explorer
```

To restore, use a fresh volume with the matching application version.
Pull or build the image, then run
`docker compose run --rm -T explorer tar -C /data -xf - < BACKUP.tar`
before startup. Check a saved search and a known month's coverage.
