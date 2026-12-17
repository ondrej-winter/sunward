# Open-Meteo IFS deployment

On an Ubuntu amd64 host with Docker and Compose, run these commands from
`open_meteo_deployment/`. Set `OPEN_METEO_DATA_DIR` in
`.env.open-meteo` to a dedicated IFS directory on the archive disk.

```sh
cp -n .env.example .env.open-meteo
./start.sh
```

Startup creates the archive directory and syncs it if needed. Use
`./refresh.sh` for every planned restart. It syncs Open-Meteo's 9 km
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
starting the API.

Measure the first regional sync against the available disk space. The
pinned downloader counts whole source objects in its overall progress.
`Downloaded bbox` lines show actual transferred bytes, including any
merged gaps fetched and discarded on write. The downloader can copy
a whole object if its layout cannot be cropped. Check installed size on
the archive filesystem. [Pinned regional sync implementation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Commands/SyncCommand.swift)

## Verify the archive

Use these checks for troubleshooting or to measure Ubuntu disk usage.

On Ubuntu, check whether the bootstrap container is running and confirm
which directory the API is serving. Use project `open-meteo-prod` on
Tuks or `sunward` for the standalone deployment.

```sh
project=open-meteo-prod
docker ps --filter "label=com.docker.compose.project=$project" \
  --filter label=com.docker.compose.service=open-meteo-bootstrap
api_id=$(docker ps -q --filter "label=com.docker.compose.project=$project" \
  --filter label=com.docker.compose.service=open-meteo)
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
Use `http://127.0.0.1:8080` for that tunnel or `https://meteo.tuks.cz` for
Tuks. For the client checks, shortlist import and offline comparison, see
[Import and compare ECMWF IFS from 2017](../README.md#import-and-compare-ecmwf-ifs-from-2017).

If recent data appears delayed after refresh, choose a completed UTC date
and check that the hosted archive serves it before testing the same date
on Tuks. Both diagnostics should show six fields with complete coverage.
December 15, 2026 passed on the hosted archive.

```sh
recent_date=2026-12-15
OPEN_METEO_BASE_URL=https://archive-api.open-meteo.com \
  uv run sunward diagnose --model ecmwf_ifs --start "$recent_date" --end "$recent_date"
OPEN_METEO_BASE_URL=https://meteo.tuks.cz \
  uv run sunward diagnose --model ecmwf_ifs --start "$recent_date" --end "$recent_date"
```
