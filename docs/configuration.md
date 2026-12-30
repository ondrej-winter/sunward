# Sunward runtime settings

Local exploration, catalogue builds and offline reports need no configuration
file. Set shell variables or copy selected lines from [`.env.example`](../.env.example)
to `.env`.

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

Use one cache for build, refresh, prefetch and exploration.
`AppSettings.geonames_dir` resolves to `catalogue-europe/` inside it
(default `.sunward-cache/catalogue-europe/` locally or
`/data/cache/catalogue-europe/` on the server). For offline inputs pass
`--geonames DIR` to `catalogue build` or `explore`. Remove obsolete
`SUNWARD_GEONAMES` entries. Sunward ignores them.

Changing paths leaves files in place. Stop all writers before copying
a cache. Keep custom storage outside tracked source directories.

**Archive routing**

- CLI archive commands append `/v1/archive` to the configured origin.
  A trailing slash and port 1–65535 are allowed. Omit credentials, paths,
  query strings and fragments. Reports and cache metadata show the endpoint.
- Local exploration and `public` prefetch reach the [Tuks archive](../README.md#map-and-weather-access)
  over HTTPS. Hosted exploration and `internal` prefetch use
  `http://ifs-archive:8080/v1/archive` via Docker DNS. Switching the CLI
  route preserves the public Tuks URL for storage and resume checks.

Favourites, saved searches and default exclusions live in browser `localStorage`.
The explorer no longer accepts `--workspace` or reads `SUNWARD_WORKSPACE_DIR`.

## How Python selects values

In descending priority, Python uses explicit CLI flags, process variables,
the working directory's UTF-8 `.env`, then built-in defaults. It accepts
both names in the table regardless of case. Within each source, the variable
wins over the DTO field. Either shell spelling beats both file spellings.
For example, shell `PORT` overrides file `SUNWARD_PORT`. If another app owns
that variable, set `SUNWARD_PORT` in the shell or pass `--port`.

Sunward trims whitespace and rejects selected blank values. Omit optional
entries to use defaults. Relative paths start at the working directory.
A literal `~` stays literal. For unreadable `.env` files, check permissions
and encoding.

Launchers use `pydantic-settings` once per command or server start. Restart
the explorer after changes. Help and version skip configuration. Each
operation validates only its own settings, so an invalid archive URL leaves
offline comparisons usable.

## Diagnostic events

With `SUNWARD_DIAGNOSTICS=1`, Sunward writes one JSON line per completed
operation to stderr. See [local diagnostics](../README.md#local-diagnostics)
for filters and recovery steps.

| Event | What it covers |
| --- | --- |
| `sunward.command` | Dispatch through return or exception, with exit code when known. Excludes parsing, settings validation, help and version. |
| `sunward.http` | API request through response headers or error. Reports the route template, method and available status. Early rejections use `unmatched`. Excludes static assets and successful download status polls. |
| `sunward.download` | One worker run per start or resume. An HTTP acknowledgement confirms submission only. |
| `sunward.recovery` | Checkpoint restoration. Idle recovery emits nothing. Invalid recovery omits job ID and progress counts. |

Each event includes UTC completion time, operation, outcome, severity and
monotonic `elapsed_ms`. Failures are errors. Conflicts, degraded checks,
incomplete work and invalid recovery are warnings. Other outcomes are
informational.

- Match runs by `job_id`. Completion can precede the HTTP acknowledgement.
  Keep IDs local. Events omit raw inputs, approval tokens and exception text.
- `attempts` includes `retries`. Count `timeouts` separately from other
  `transport_errors`. `http_errors` counts unsuccessful responses.
  `archive_ms` sums request time including body transfer, excluding backoff
  and JSON decoding. Concurrent requests can overlap.
- `cached` and `missing` count unique cell-days at preview. `written` and
  `remaining` cover the original gaps, including days another writer filled
  before resume. Use the latest counts. Never sum progress across resumes.

## Application boundary

[AppSettings](../src/sunward/features/runtime_configuration/application/dtos/app_settings.py)
is a frozen dataclass defining local and hosted defaults without reading
the environment. Hosted exploration and `prefetch` default to `ifs-europe`.
Local `explore` selects the historical cache for December replay or if the
built catalogue is absent. An explicit `--dataset` takes precedence for
that command. Downloads record UTC retrieval time.

[EnvSettings](../src/sunward/features/runtime_configuration/adapters/inbound/env_settings_adapter/settings.py)
validates input with `pydantic-settings`. The [adapter](../src/sunward/features/runtime_configuration/adapters/inbound/env_settings_adapter/adapter.py)
overrides defaults only for supplied values. Tests can construct settings
directly. Import checks keep the application independent of Pydantic.
Update both the DTO field and input mapping for each new option.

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

The image excludes the settings file. The hosted explorer requires no login.
None of these settings is a secret, but paths and hostnames may be private.
Keep them out of logs. Avoid serializing settings or dumping exception locals.
