# Deploy Sunward

One Ubuntu amd64 machine runs the explorer and the Open-Meteo IFS
API in [one Compose project](deploy/compose.yaml). Use Docker with the
Compose plugin and the existing Traefik `edge` network, `websecure`
entrypoint and `letsencrypt` resolver. Point a dedicated DNS name at the
server. Preserve the Host header.

**The explorer requires no login.** Anyone who can reach it can view
shared weather and control server downloads. For private access, restrict
the route in Traefik or on the network.

| Service | Storage | Access |
| --- | --- | --- |
| `explorer` | `sunward-web_data` at `/data` for the catalogue and weather cache | HTTPS via Traefik, internal port 8765 |
| `open-meteo` | Host IFS directory mounted read-only at `/app/data` | Docker alias `ifs-archive:8080`, host loopback by default |
| `open-meteo-bootstrap` | Same IFS directory, writable as `999:999` | One-off sync job only |

## First deployment

Copy `deploy/` to the server, including `.env.example` and both
executable scripts. Run `cd sunward/deploy` and `cp -n .env.example .env`.
With `SUNWARD_VERSION=latest` or the setting omitted, `./start.sh` pulls
`ghcr.io/ondrej-winter/sunward:latest`. To pin a [release](README.md#releases),
use a tag such as `SUNWARD_VERSION=v0.1.1` or copy the tag and digest
assignment from the publish job summary. Replace any old `SUNWARD_IMAGE`
setting with `SUNWARD_VERSION` before upgrading to retain a pin.
For a private package, sign in
with `docker login ghcr.io` as the user running Compose with package read
access. Startup pulls the selected image and stops if the pull fails.

To build on the server instead, set `SUNWARD_VERSION=local`
in `deploy/.env` and use the full source bundle.
Run `make deploy-bundle` in the development checkout and transfer
`.tmp/sunward-web.tar.gz` to the server. It excludes live settings,
credentials, weather and installed dependencies.
Unpack the whole bundle together. The explorer build uses the parent
of `deploy/` as its context.

```sh
mkdir -p sunward
tar -xzf sunward-web.tar.gz -C sunward
cd sunward/deploy
cp -n .env.example .env
```

Edit `deploy/.env` using the [example settings](deploy/.env.example).
Use the uppercase Compose names. The image includes `pydantic-settings`
and validates the explorer settings on startup.

- Set `SUNWARD_HOST` to the explorer's bare lowercase DNS name.
- Set `OPEN_METEO_DATA_DIR` to the **absolute path of the existing IFS
  directory** containing `ecmwf_ifs/`, or a dedicated new directory
  on the archive disk. Check the disk is mounted. A missing or incomplete
  archive triggers a large regional sync on startup.
- To continue serving the public Tuks API for the local explorer and
  local `prefetch`, set `OPEN_METEO_PUBLIC=true` and keep
  `OPEN_METEO_PUBLIC_HOST=meteo.tuks.cz`. This exposes only
  `/v1/archive` through Traefik. Leave it
  disabled for hosted-only use. The hosted app always uses Docker DNS.
  Both services also join the shared `edge` network, so other containers
  there can reach the API directly.
- Optionally set `SUNWARD_DIAGNOSTICS=1` for JSON summaries in the
  explorer logs. Shell values override the UTF-8 file. See the
  [settings reference](docs/configuration.md).

### Moving from separate deployments

Use a fresh extraction directory. Copy the old web hostname and diagnostics
setting into the new `.env` and reuse the old Open-Meteo archive path,
host binding and port. The Compose project stays `sunward-web` so the
existing volume is reused. Keep that volume and the IFS files in place.
Skip the optional import when reusing the volume.

Before switching, finish any active sync, pause downloads and stop the old
services from their original directories. Disable the old Open-Meteo
refresh schedule or point it at the new `deploy/refresh.sh`. Avoid running
two API containers on the same host port or two writers on one archive.
Keep the previous configurations and a backup for rollback.

### Start both services

Run all server commands below from `deploy/`. To seed a fresh explorer
volume from a Mac, do the [optional import](#optional-import) first.

```sh
docker network inspect edge >/dev/null
docker compose config --quiet
./start.sh
docker compose ps
```

`./start.sh` creates the archive directory if necessary, checks the
historical inventory and syncs missing files before starting the API and
explorer. A complete archive is reused. The first sync can
take a long time. Check [disk usage and the API](#verify-the-archive)
before relying on fresh weather.

Open the configured HTTPS address. The explorer should load directly.

The first start downloads GeoNames (about 423 MB in December 2026) and
builds the catalogue before accepting requests. Subsequent starts check
the stored exports and reuse them. Inspect startup with
`docker compose logs -f explorer` from a second shell. Check outbound
access to `download.geonames.org` if setup fails. A damaged catalogue
requires restoration from backup. The health check expects HTTP 200
from `GET /`. It does not check the archive or map provider.

## Storage

Keep `SUNWARD_DATA_DIR` unset to reuse `sunward-web_data`. To place all
explorer data on a host disk, create a dedicated directory writable by
UID/GID `10001:10001` and set `SUNWARD_DATA_DIR` to its absolute host path
in `deploy/.env`. For example, on a fresh machine run
`sudo install -d -m 0700 -o 10001 -g 10001 /srv/sunward` and set
`SUNWARD_DATA_DIR=/srv/sunward`. Keep the Open-Meteo archive separate.

Inside the container, `SUNWARD_CACHE_DIR` defaults to `/data/cache`.
Keep it under `/data` for persistence.
Changing a path does not migrate files. Stop the explorer and back up the
original data before switching. Restore the backup to the new location
before startup to preserve the cache.

Saved searches, favourites and default exclusions live in each browser's
`localStorage`. They survive container upgrades at the same address.
Another browser profile, device, host, scheme or port has separate storage.
Clearing site data removes these items. Server backups cannot restore them.

## Everyday use

Open a town for a missing month to check the internal weather connection.
Save a favourite and reload the page to check browser storage. For a larger search,
choose **Check search coverage**, inspect the estimate
and select **Start download**. Published days are reusable. Downloads run
on the server after the tab closes. After interruption, use **Resume
download** to continue. [Weather controls](README.md#map-and-weather-access)

Unsaved view changes stay in the current tab. The browser requests map tiles directly.
If the archive is unavailable, previously downloaded weather remains usable
while Sunward is reachable. Watch server disk usage as coverage grows.

## Prefetch weather

The explorer image sets `SUNWARD_PREFETCH_ROUTE=internal`. The CLI uses
the same Docker address as the hosted explorer even when the public
Open-Meteo route is disabled. Preview the missing weather before starting.

```sh
docker compose exec explorer sunward prefetch --year 2025 --dry-run
docker compose exec explorer sunward prefetch --year 2025 --concurrency auto --start-download
```

In the explorer container console, omit `docker compose exec explorer`.
The optional [auto setting](README.md#fetch-weather-later) adjusts between
1 and 32 requests. Omit `--concurrency` to keep the fixed default of 8.
To resume after an interruption or image upgrade, wait for the previous
writer to exit and repeat the same selection. The JSON `source` remains
the public Tuks URL so existing checkpoints and cached days stay valid.

To cancel the current CLI or explorer download and keep cached days, run
this from a second terminal in `deploy/`.

```sh
docker compose exec explorer sunward prefetch --cancel
```

If the response says `cancelling`, wait for in-flight work to finish before
starting another download. A paused checkpoint is cleared immediately.
This command leaves the Open-Meteo archive sync alone.

## Refresh the town catalogue

After the first download, GeoNames updates are manual. Let active downloads
finish, then run these commands from `deploy/` to update the explorer's
persistent cache.

```sh
docker compose stop explorer
docker compose run --rm -T explorer sunward catalogue refresh
docker compose start explorer
```

The command downloads `allCountries.zip` and `countryInfo.txt` and records
the UTC retrieval time in `catalogue-europe/scope.json`. Allow space for
the new build alongside the current catalogue and any previous backup.
If the download or validation fails, start the explorer again to use the
existing catalogue. After a successful refresh, the previous full snapshot
is in `catalogue-europe-previous/` under `SUNWARD_CACHE_DIR`. To roll back,
stop the explorer, move `catalogue-europe/` aside and rename the backup to
`catalogue-europe/` before starting it again.

Open-Meteo stays up and cached weather remains available on restart.

## Refresh the archive

Run `./refresh.sh` to sync newer files and recreate only the API. The
explorer stays up. The sync covers Open-Meteo's 9 km
ECMWF IFS archive from January 2017 through
the current UTC year, using the European bounds 27°–82° N and
32° W–60° E. It fetches hourly temperature, precipitation and direct
radiation plus static files. Open-Meteo reuses the downloaded files
on later runs. [Open-Meteo Open Data](https://github.com/open-meteo/open-data)

The API mounts the same archive read-only. The refresh recreates the
API only after the sync and historical file checks pass. Rerun the same
command after an interruption. Docker's automatic crash recovery opens
the files already on disk. Use `./start.sh --sync sample` to fetch only
2017 or `./start.sh --sync full` to fetch the full archive without
starting either service.

Measure the first regional sync against the available disk space. The
pinned downloader counts whole source objects in its overall progress.
`Downloaded bbox` lines show actual transferred bytes, including any
merged gaps fetched and discarded on write. The downloader can copy
a whole object if its layout cannot be cropped. Check installed size on
the archive filesystem. [Pinned regional sync implementation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Commands/SyncCommand.swift)

## Verify the archive

Use these checks for troubleshooting or to measure Ubuntu disk usage.

```sh
docker ps --filter label=com.docker.compose.project=sunward-web \
  --filter label=com.docker.compose.service=open-meteo-bootstrap
api_id=$(docker compose ps -q open-meteo)
docker inspect --format '{{.Config.Image}} started {{.State.StartedAt}}{{range .Mounts}}{{if eq .Destination "/app/data"}}{{printf "\n%s -> %s writable=%t" .Source .Destination .RW}}{{end}}{{end}}' "$api_id"
```

If the bootstrap filter is empty, check the refresh command's exit status
to tell whether it finished successfully. The mount should show the IFS
directory at `/app/data` with `writable=false`.

After refresh exits successfully, use the mounted source from that
output for `archive_dir` and record the installed size, free space and IFS
inventory. The example uses the Tuks path.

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

Skip this section to start empty. To reuse a local European catalogue,
weather and paused progress, stop all local writers first. From the
checkout on the Mac, package the existing cache separately.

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

- When upgrading from SQLite, keep the old `workspace.sqlite3` file for
  reference. The new app leaves it untouched. Recreate any items you want
  in your browser. Remove `SUNWARD_WORKSPACE_DIR` from old deployment files.
- Before updates, finish downloads, back up the data and keep the previous
  image digest and deployment files. When following `latest`, record the
  running digest before pulling a newer image. For pinned releases, update
  the deployment files and `SUNWARD_VERSION` together, preserving other settings.
  For source builds, unpack the new bundle in the same directory. Repeat
  `./start.sh` from `deploy/`. Keep the Compose project name
  and data volume. Avoid `down -v`, which deletes the data. Use one replica.
- Check `docker compose exec -T explorer sunward --version`, health,
  page load and a known town's weather. If an upgrade fails, restore the
  previous deployment files and set `SUNWARD_VERSION` to the previous
  release tag or restore the previous source bundle. Repeat
  `./start.sh` and these checks. Restore the matching data backup first
  if a release changed the storage format.
- Upgrading from a version with a login leaves any existing `/data/password`
  untouched. The explorer ignores it. Update the Compose health check and
  image together.
- For a consistent backup, stop the app and copy the volume. The archive
  includes the catalogue, cached weather and any old password file.
  Keep it private and store a copy off the server. Back up the IFS bind
  mount separately or rebuild it with a sync.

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
