# Sunward · European Climate Explorer

## Problem Statement

How might I shortlist European places for a winter stay by counting sunny, dry, mild days and comparing them with Sanremo, using data I can keep and query offline on my Mac?

## Recommended Direction

Keep the Open-Meteo Docker Compose configuration and the local Python CLI in this repository. The operator deploys Compose on Ubuntu. The CLI runs on macOS and compares a configurable shortlist. Use Nice, Sanremo, and Genoa for the 2025 pilot. After deployment, the Sanremo diagnostic checks archive coverage before the pilot import. The cached pilot then supports December comparisons and changes to dates or thresholds offline.

## Key Assumptions to Validate

- [ ] The Compose deployment serves all six daily fields with usable units, dates and coordinates once the operator supplies the required archive data. Run the small Sanremo request when `OPEN_METEO_BASE_URL` is available. Report connectivity and distinguish a successful response with gaps from an unreachable endpoint.
- [ ] A cached import can survive interruptions and support repeat comparisons. Use clearly marked synthetic fixtures to verify the exact ranking, equivalent reruns and offline threshold changes. Cover equality, nulls, zero daylight, unit conversion, duplicate grid cells, leap days and dates across New Year.
- [ ] The comparison is interpretable at ERA5 resolution. Label sunshine as a model estimate, flag shared grid cells and display valid versus expected days for each metric. Verify that incomplete periods are excluded from the affected metric’s ranking by default and that missing values remain distinct from zero.

## MVP Scope

- **Serve.** Provide a Docker Compose file for Open-Meteo on Ubuntu, with documented archive data mounts and connection settings for direct private access or an SSH tunnel.
- **Retrieve.** Accept a CSV with stable location IDs, names and coordinates, plus inclusive dates. Use only the configured Open-Meteo `/v1/archive` endpoint with `models=era5`, `timezone=UTC` and `elevation=nan`. Retrieve sunshine and daylight duration in seconds, mean/min/max temperature in °C and precipitation in mm. Provide an example environment file and require endpoint configuration only for network commands.
- **Store.** Separate retrieval, storage and analysis. Cache validated daily rows in local Parquet by dataset, location and date, with source, model, requested and returned coordinates, units and UTC day basis. Bound retries, preserve successful imports and report gaps, elapsed time, rows and disk usage. Keep downloads and secrets out of Git.
- **Compare.** Use DuckDB for annual, monthly and custom date ranges, with readable tables and CSV export. Rank by sunny days, sunshine hours or pleasant winter days. Show average daily mean temperature, highs and lows, plus the sunny, mostly sunny, gloomy, wet and both pleasant-day counts. Default thresholds are 70% sunshine for sunny and 50% for mostly sunny, under one hour for gloomy, and at least 1 mm for wet. Both pleasant metrics require at least 50% sunshine and under 1 mm of rain, with highs of at least 15 °C for winter and 18–27 °C inclusive for the general metric. Compute sunshine fractions only for positive daylight. Flag zero daylight and missing inputs separately.
- **Verify.** Prefer Python 3.13, uv, httpx, pytest and Ruff. Provide copyable README commands covering Compose validation, local setup, diagnostics, pilot import, offline ranking, CSV export and tests.

## Not Doing and Why

- **Europe-wide discovery and climate conclusions.** The 2025 pilot validates the software. Native-grid land scanning, town matching, the 2006–2025 comparison and comparable five- and ten-year windows follow after validation.
- **Expanded analysis and presentation.** Prague as a reference, gloomy streaks, year-to-year reliability, SARAH-3, station checks and an interactive map are follow-on work. Keep each pilot metric visible on its own.
- **Server operations.** Ubuntu provisioning, deployment and archive synchronization remain with the operator. The Python app stores imported data and performs all analysis on macOS.

## Open Questions

- Does the private endpoint satisfy the pilot’s data contract once the service is deployed and populated with archive data? The Sanremo diagnostic is the first live check. The fixture workflow can establish software behavior before deployment.
