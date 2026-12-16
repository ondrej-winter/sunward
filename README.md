# Sunward

Sunward is a CLI project for comparing sunny, dry and mild winter days across
European locations. The [European Climate Explorer specification](docs/specs/european-climate-explorer-spec.md)
describes the pilot. The CLI imports daily ERA5 data and compares the cached results offline.

## Open-Meteo pilot deployment

The [deployment runbook](open_meteo_deployment/README.md) covers staging the
ERA5 archive on Ubuntu and checking it from macOS. The
[client environment example](.env.example) gives the endpoint setting.

## Local setup

Install [uv](https://docs.astral.sh/uv/) and run these commands from the repository
root. The project uses Python 3.13 for development.

```sh
uv sync --locked --group dev
uv run sunward --help
uv run sunward --version
```

## Run the 2025 pilot

The [pilot shortlist](examples/pilot.csv) contains Nice, Sanremo and Genoa.
Set `OPEN_METEO_BASE_URL` to the base URL of the archive service. The CLI
appends `/v1/archive`. The current Tuks deployment is reachable over HTTPS.

```sh
export OPEN_METEO_BASE_URL=https://meteo.tuks.cz
uv run sunward diagnose
uv run sunward import examples/pilot.csv --start 2025-01-01 --end 2025-12-31
```

The diagnostic checks Sanremo on December 29–31, 2025. Use `--start` and
`--end` to select other UTC dates. A complete diagnostic and a complete
import exit with code zero. Responses with gaps or request failures exit
with code one and report coverage or the error for each affected location.

The import writes Parquet under the ignored `.sunward-cache/` directory.
Successful locations remain available after an interrupted import.
Rerunning the import merges days by dataset and location ID. Use the same
`--dataset` and `--cache-dir` on import and comparison to select a different
cache. The defaults are `pilot` and `.sunward-cache/`.

The December comparison and its CSV export run offline.

```sh
unset OPEN_METEO_BASE_URL
uv run sunward compare examples/pilot.csv --month 2025-12 --rank-by sunny-days \
  --csv .sunward-cache/december-2025.csv
```

Use `--year YYYY` or `--start YYYY-MM-DD --end YYYY-MM-DD` for other
inclusive UTC periods. The ranking options are `sunny-days`,
`sunshine-hours` and `pleasant-winter-days`. For example,
`--sunny-fraction 0.8` raises the sunny threshold to 80 percent using
the same cached days. The report shows the selected thresholds and coverage
for each metric. Locations with incomplete coverage for the ranking metric
appear without a rank. The software tests use explicitly synthetic weather
responses and shortlists.

## Verification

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
