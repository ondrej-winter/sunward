# Open-Meteo pilot deployment

The pilot runs on Ubuntu amd64 with Docker Engine and the Compose plugin.
Install `curl` and `jq` on Ubuntu and macOS for the smoke check. The image
is pinned to the Open-Meteo 1.9.0 amd64 digest, and its Skylake build
requires AVX2, BMI and FMA support. Both containers run as UID and GID
`999:999`. The API reads the archive from its read-only `/app/data` bind
mount with the remote backend disabled.
[Docker Engine for Ubuntu](https://docs.docker.com/engine/install/ubuntu/) ·
[Open-Meteo 1.9.0](https://github.com/open-meteo/open-meteo/releases/tag/v1.9.0)

## Configure the Ubuntu host

Run the Ubuntu commands from `open_meteo_deployment/`. Copy the server
settings to the ignored `.env.open-meteo`. Set the archive and staging
paths to distinct absolute paths outside the checkout, on the same
filesystem. Clear inherited overrides so the two settings files control
Compose. The pinned image digest is in `.version.env`.

```sh
cp -n .env.example .env.open-meteo
unset OPEN_METEO_DATA_DIR OPEN_METEO_STAGING_DIR OPEN_METEO_BIND_ADDRESS OPEN_METEO_PORT OPEN_METEO_IMAGE_DIGEST
docker version
docker compose version
docker compose --env-file .version.env --env-file .env.open-meteo --profile bootstrap config
docker compose --env-file .version.env --env-file .env.open-meteo --profile bootstrap config --quiet
```

Confirm the image, the two bind sources and the published address. Confirm
that the address belongs to the host and the port is free. Allow 1.36 GiB
for the boundary sample and 10.64 GiB per full archive, plus space for
image layers, auxiliary files and unfinished downloads. During refresh
both the serving and staged copies can occupy disk space.
The [archive inventory](../docs/plans/open-meteo-deployment-plan.md#t1-evidence)
lists the paths and date boundaries.

## Stage and test the boundary sample

For the initial pilot, run the sample before the full transfer. The
bootstrap creates the staging directory and checks all eight required
files. Rerun the same command after an interruption. Native sync compares
local file sizes and modification times and reuses completed downloads.
A compatible existing archive can be copied into staging using the same
relative paths. UID 999 must be able to traverse its directories and read
its files. [Open-Meteo Open Data](https://github.com/open-meteo/open-data#data-organization)

```sh
./start.sh --sync sample
docker compose --env-file .version.env --env-file .env.open-meteo \
  run --rm --entrypoint /bin/sh open-meteo-bootstrap \
  -ec 'id; command -v flock; exec ./openmeteo-api sync --help'
```

On an unused standalone deployment, serve the sample through a temporary
read-only bind and check both date windows from Ubuntu. The temporary
sample server stops when the block exits. Update the smoke URL if the
configured bind address or port differs.

```sh
(
  set -eu
  . ./.env.open-meteo
  export OPEN_METEO_DATA_DIR="$OPEN_METEO_STAGING_DIR"
  compose() {
    docker compose --env-file .version.env --env-file .env.open-meteo "$@"
  }

  compose run --rm -T --entrypoint /bin/sh open-meteo -s -- check sample < archive.sh
  compose up --detach open-meteo
  trap 'compose stop open-meteo' EXIT
  compose ps
  compose logs --tail=100 open-meteo
  export OPEN_METEO_BASE_URL=http://127.0.0.1:8080
  sh smoke.sh december
  sh smoke.sh january
)
```

## Start or refresh the full archive

After the sample passes, use `./start.sh` to install the full archive and
start the API. Startup syncs and verifies all 56 required files in staging
when the serving archive is absent. With an existing serving archive, it
checks the files through the read-only mount before starting. The explicit
`./start.sh --sync full` command syncs and checks staging for inspection.

```sh
./start.sh
docker compose --env-file .version.env --env-file .env.open-meteo ps
docker compose --env-file .version.env --env-file .env.open-meteo logs --tail=100 open-meteo
```

Run `./refresh.sh` to pull the pinned image and sync the archive. It checks
the staged files through the read-only mount, switches the serving
directory and recreates the container. After a successful switch, the old
archive becomes staging for the next refresh. Update `.version.env` before
refreshing to a new image. Run the smoke checks after either command.

If a download or staged check fails, the serving archive is still in place.
Retry the same command to reuse the staged files. If a directory switch
was interrupted, run `./start.sh` to recover. For a failed upgrade, restore
the previous image digest and configure distinct serving and staging
paths with the previous archive as the serving source. Recreate with
`./start.sh --force-recreate` and repeat the smoke checks.

## Connect from macOS

Use the Ubuntu loopback bind and an SSH tunnel. Use Docker Engine 28.0.0
or newer for this setup. Older versions can expose loopback-published ports
to hosts on the same layer-2 network.
[Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 user@ubuntu-host
```

The first port is the Mac listener and the last port is the published
Ubuntu port. In a separate Mac shell, enter `open_meteo_deployment/` and
export the base URL from the [client example](../.env.example). If you
change the Mac listener, update the URL accordingly. The check appends
`/v1/archive` to the URL.

```sh
export OPEN_METEO_BASE_URL=http://127.0.0.1:8080
sh smoke.sh december && sh smoke.sh january
```

For direct private access, set `OPEN_METEO_BIND_ADDRESS` to a specific
Ubuntu private interface reachable from the Mac and use its address and
published port in the URL. Restrict access to the intended network and
verify that restriction from both sides. Docker's forwarding rules can
bypass UFW, so apply the restriction through the controls for the host's
Docker firewall backend.
[Docker firewall behavior](https://docs.docker.com/engine/network/packet-filtering-firewalls/)

## Record the smoke checks

The pilot uses these GeoNames city points. Reuse the same IDs for imports.
[Nice](https://www.geonames.org/2990440/nice.html) ·
[Sanremo](https://www.geonames.org/3167777/sanremo.html) ·
[Genoa](https://www.geonames.org/3176219/genoa.html)

```csv
location_id,name,latitude,longitude
nice,Nice,43.70313,7.26608
sanremo,Sanremo,43.81725,7.77720
genoa,Genoa,44.40478,8.94439
```

The Sanremo check prints the HTTP status, returned coordinates, dates,
units and valid observation counts. A transport failure points to the
bind, route or tunnel. An HTTP or API failure reports the response body or
reason. An invalid response or incomplete coverage exits with an error.
For coverage gaps, check the archive mount, permissions and boundary files.
[Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

Record the archive identity, image digest, read-only mount, published
address, Mac route and complete smoke results from the Mac before and after
another Ubuntu service recreation.

```sh
docker compose --env-file .version.env --env-file .env.open-meteo ps
container=$(docker compose --env-file .version.env --env-file .env.open-meteo ps -q open-meteo)
docker inspect --format '{{.Config.Image}} {{json .Mounts}} {{json .NetworkSettings.Ports}}' "$container"
./start.sh --force-recreate
```
