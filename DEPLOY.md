# Deploy Sunward

Run one private explorer behind the Tuks HTTPS proxy. Docker Compose builds
the browser and Python API together. A single process owns the search
results and download worker. The named volume `sunward-web_data` holds
everything that must survive a new container.

## First deployment

1. Point a dedicated DNS name at the server. The Compose file uses the
   existing Traefik `edge` network, `websecure` entrypoint and `letsencrypt`
   certificate resolver. Serve the app at the root of its own HTTPS host.
   Preserve the original Host and Authorization headers. Port 8765 stays
   internal to Docker.
2. Run `make web-bundle` in the development checkout. Transfer
   `.tmp/sunward-web.tar.gz` to the server. The bundle excludes your
   weather, workspace, credentials and installed dependencies.
3. On the server with Docker Compose installed, unpack into a dedicated
   directory and set the real hostname in `.env`. Use a bare lowercase DNS
   name. The example below is a placeholder.

```sh
mkdir -p sunward-web
tar -xzf sunward-web.tar.gz -C sunward-web
cd sunward-web
printf 'SUNWARD_HOST=sunward.example.com\n' > .env
docker network inspect edge >/dev/null
docker compose config --quiet
```

To bring existing data over, follow [the optional import](#optional-import)
before the first start. Otherwise go straight to startup.

```sh
docker compose up --build -d --wait
docker compose exec -T explorer cat /data/password
```

Open the configured HTTPS address and sign in as **sunward** with the
generated password. Store it privately. Everyone with this credential can
read and change the same workspace and approve downloads. Use trusted
devices because browsers can remember HTTP Basic credentials.

The first start downloads GeoNames (about 423 MB in December 2026) and
builds the catalogue before accepting requests. Subsequent starts check
the stored exports and reuse them. Inspect startup with
`docker compose logs -f explorer` from a second shell. Check outbound
access to `download.geonames.org` if setup fails. A damaged catalogue
requires restoration from backup. The health check expects the login
challenge. It does not check the external weather or map providers.

## Everyday use

Use the browser from any device. Weather comes from the existing
`meteo.tuks.cz` archive. Opening a town can fill one small gap. For a
larger search, choose **Check search coverage**, inspect the estimate
and select **Start download**. Published days are reusable. Downloads run
on the server after the tab closes. After interruption, use **Resume
download** to continue. [Weather controls](README.md#map-and-weather-access)

A new browser can reopen saved searches and favourites. Unsaved view
changes stay in the current tab. The browser requests map tiles directly.
If the archive is unavailable, previously downloaded weather remains usable
while Sunward is reachable. Watch server disk usage as coverage grows.

## Optional import

Skip this section to start empty. To reuse a local European catalogue,
weather and paused progress, stop all local writers first. From the
checkout on the Mac, package the existing cache separately.

```sh
mkdir -p .tmp
COPYFILE_DISABLE=1 tar -cf .tmp/sunward-cache.tar -C .sunward-cache .
```

Transfer that private archive to the server. From the server deployment
directory, run the following against a **fresh** volume. The directory
creation prevents merging with an existing cache. Keep the original until
you have checked the hosted results.

```sh
docker compose build explorer
docker compose run --rm -T explorer sh -ec 'mkdir /data/cache && tar -C /data/cache -xf -' < sunward-cache.tar
```

The hosted explorer uses `catalogue-europe` and dataset `ifs-europe`.
A paused checkpoint stays paused. If you have personal records, separately
transfer the stopped Mac app's
`~/Library/Application Support/Sunward/workspace.sqlite3` (or your custom
workspace file). Import it before startup, also into a fresh directory.

```sh
docker compose run --rm -T explorer sh -ec 'mkdir /data/workspace && cat > /data/workspace/workspace.sqlite3' < workspace.sqlite3
```

Continue with [startup](#first-deployment). Check a known town, favourites
and any paused job in the browser. The installations are independent after
this copy.

## Update and back up

- For updates, unpack the new bundle in the same directory and repeat
  `docker compose up --build -d --wait`. Keep the Compose project name
  and data volume. Avoid `down -v`, which deletes the data. Use one replica.
- To rotate the credential, run
  `docker compose exec -T explorer mv /data/password /data/password.old`,
  then `docker compose restart explorer`. Retrieve the new password as
  above. Only the new password works after restart.
- For a consistent backup, stop the app and copy the volume. The archive
  includes the password, workspace, catalogue and weather. Keep it private
  and store a copy off the server.

```sh
umask 077
docker compose stop explorer
docker compose run --rm -T explorer tar -C /data -cf - . > "sunward-$(date -u +%Y%m%dT%H%M%SZ).tar"
docker compose start explorer
```

To restore, use a fresh volume with the matching application version.
Build the image, then run
`docker compose run --rm -T explorer tar -C /data -xf - < BACKUP.tar`
before startup. Check a saved search and a known month's coverage.
