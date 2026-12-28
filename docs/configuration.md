# Sunward runtime settings

Local exploration, catalogue builds and offline reports work without a
configuration file. Set only the values you need in the shell or copy the
relevant lines from [`.env.example`](../.env.example) to `.env`.

## Python settings

| Variable | DTO field | Format and example | Default or requirement | Use and CLI override |
| --- | --- | --- | --- | --- |
| `SUNWARD_CACHE_DIR` | `cache` | Directory, `/mnt/weather` | Local `.sunward-cache`, hosted `/data/cache` | Catalogue, Parquet, checkpoints and writer locks. `--cache-dir` |
| `SUNWARD_ASSETS_DIR` | `assets` | Directory, `./build/web` | `web/dist` | Local explorer browser files. `--assets` |
| `SUNWARD_PORT` | `port` | Integer 1–65535, e.g. `9000` | `8765` | Local loopback server. `--port` |
| `SUNWARD_DIAGNOSTICS` | `diagnostics_enabled` | `1` enables JSON summaries | Off. All other nonblank strings leave it off. | CLI, request and worker diagnostics on stderr |
| `OPEN_METEO_BASE_URL` | `open_meteo_base_url` | HTTP(S) origin, `http://127.0.0.1:8080` | Required for archive commands | `diagnose`, `import`, `import-grid` and the Ligurian probe |
| `SUNWARD_HOST` | `hosted_hostname` | Lowercase DNS name, `sunward.example.com` | Required for hosted startup | HTTPS origin, proxy routing and health check |
| `SUNWARD_PREFETCH_ROUTE` | `prefetch_route` | `public` or `internal` | `public` locally, `internal` in the explorer image | `prefetch --start-download` only |

None of these settings is a secret. Paths and hostnames can still be
private. Keep them out of logs and avoid serializing the settings object.

Use the same cache directory for catalogue build, refresh, prefetch and
exploration. `AppSettings.geonames_dir` always points to `catalogue-europe/`
under that directory. It defaults to `.sunward-cache/catalogue-europe/`
locally and `/data/cache/catalogue-europe/` on the server.
For offline inputs, pass `--geonames DIR` to `catalogue build` or `explore`.
Remove any old `SUNWARD_GEONAMES` entry from your environment. Sunward ignores it.

A path change does not move files. Stop all writers before copying a cache. Keep custom storage outside tracked source directories.

Sunward appends `/v1/archive` to the CLI archive origin. A trailing slash and
a port from 1 through 65535 are allowed. Omit credentials, paths, query
strings and fragments. The endpoint appears in reports and cache metadata.
The local explorer and the `public` prefetch route use the
[Tuks archive](../README.md#map-and-weather-access) over HTTPS.
The hosted explorer and the `internal` prefetch route use
`http://ifs-archive:8080/v1/archive` over Docker DNS. Both routes use
the public Tuks URL for storage and resume checks. Changing the route
only changes how the CLI reaches that archive.

Favourites, saved searches and default exclusions use browser `localStorage`.
The explorer no longer takes `--workspace` or reads `SUNWARD_WORKSPACE_DIR`.

## How Python selects values

Explicit CLI flags take precedence over process environment variables,
then the UTF-8 `.env` in the working directory, then built-in defaults.
Python accepts both the variable and DTO field columns, ignoring case.
Within a source the variable wins. A process value under either spelling
beats either spelling in the file. For example, a shell `PORT` overrides
`SUNWARD_PORT` in the file. Set `SUNWARD_PORT` in the shell or use
`--port` if that variable belongs to another application.

Sunward trims surrounding whitespace and rejects selected blank values.
Remove an optional entry to use its default. Relative paths stay relative
to the working directory and a literal `~` is not expanded. Check file
permissions and encoding if Sunward cannot read `.env`.

The Python launchers use `pydantic-settings` once per command or server
start. Restart the explorer to pick up changes. Help and version skip
configuration entirely. Each operation validates only the settings it uses,
so an invalid archive URL does not block an offline comparison.

## Application boundary

[AppSettings](../src/sunward/features/runtime_configuration/application/dtos/app_settings.py)
is a frozen dataclass that owns local and hosted defaults. Constructing it
does not load environment settings. The hosted explorer uses `ifs-europe`, the same
weather cache as `prefetch`. Local `explore` selects the historical cache
for the December replay or when the built catalogue is absent. An explicit
`--dataset` overrides that selection for the command. Downloads record
their own UTC retrieval time.

[EnvSettings](../src/sunward/features/runtime_configuration/adapters/inbound/env_settings_adapter/settings.py)
uses `pydantic-settings` to validate external input. The
[adapter](../src/sunward/features/runtime_configuration/adapters/inbound/env_settings_adapter/adapter.py)
applies only supplied values to the defaults. This keeps the application
independent of Pydantic and lets tests construct settings directly.
When adding an option, update both its DTO field and its input mapping.
The import checks enforce the dependency direction.

## Hosted deployment

[Docker Compose](../DEPLOY.md) reads [`deploy/.env`](../deploy/.env.example)
and forwards `SUNWARD_HOST`, `SUNWARD_DIAGNOSTICS` and `SUNWARD_CACHE_DIR`
(default `/data/cache`) to the explorer. The cache must have an absolute
path below `/data` inside the container. Use uppercase names for Compose.
The following settings configure Docker and Traefik.

| Variable | Purpose | Default |
| --- | --- | --- |
| `SUNWARD_VERSION` | Tag for `ghcr.io/ondrej-winter/sunward`. Pin a release such as `v0.1.1` or use `local` for a source build. | `latest` |
| `SUNWARD_DATA_DIR` | Optional host directory mounted at `/data`. See [storage](../DEPLOY.md#storage). | Named volume `sunward-web_data` |
| `OPEN_METEO_DATA_DIR` | Absolute host path to the European IFS archive | Required |
| `OPEN_METEO_BIND_ADDRESS` | Host interface for archive diagnostics | `127.0.0.1` |
| `OPEN_METEO_PORT` | Host port for diagnostics, independent of the container port | `8080` |
| `OPEN_METEO_PUBLIC` | Enable the public HTTPS archive route | `false` |
| `OPEN_METEO_PUBLIC_HOST` | DNS name serving only `/v1/archive` when enabled | `meteo.tuks.cz` |

The image excludes the file. The hosted explorer requires no login.
Avoid dumping settings or exception locals, which can include private
paths and hostnames.
