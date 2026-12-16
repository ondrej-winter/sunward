# Sunward

Sunward is a CLI project for comparing sunny, dry and mild winter days across
European locations. The [European Climate Explorer specification](docs/specs/european-climate-explorer-spec.md)
describes the pilot. The current CLI supports help and version output.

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
