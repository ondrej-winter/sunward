# Open-Meteo deployment implementation plan

**Requirements basis** · [European Climate Explorer specification](../specs/european-climate-explorer-spec.md), `SUNWARD-SPEC-001` revision 3 at `22c6eee`, and the [pilot brief](../ideas/european-climate-explorer.md).

**Outcome** · A reproducible Docker Compose deployment on Ubuntu that serves the 2025 ERA5 pilot archive from operator-managed files and is reachable from macOS through the configured archive endpoint. The Compose service and runbook target the supplied Ubuntu amd64 host. The CLI diagnoses the live archive, imports daily ERA5 data and compares the cached pilot offline.

**Status** · Complete under endpoint-based acceptance on 2026-12-16. Both Sanremo boundary windows passed against the live Tuks archive.

**Verification scope** · Per the operator’s instruction on 2026-12-16, a successful live archive check is sufficient to accept the service. Host-side container and mount inspection, the missing-bind probe, `sync --help` in the running image, the pre-transfer standalone sample, and before-and-after recreation testing were skipped. The repository checks and the live client results are recorded below.

The [deployment directory](../../open_meteo_deployment/README.md) contains the Compose services, pinned image settings, server settings example, startup and refresh scripts, archive script, Sanremo smoke check and operator runbook. The root [endpoint example](../../.env.example) contains the client setting. Python diagnostics, import, caches, comparison and export are separate implementation work. Ubuntu provisioning, deployment and archive synchronization belong to the operator.

| Specification | Scope in this plan | Tasks |
| --- | --- | --- |
| R1, AC1 | Compose validation, documented archive mount and operator verification of Mac access | T1, T2, T3, T4 |
| R2 | Example environment file and deployed base URL handoff | T3, T4 |
| R7, deployment portion of AC5 | Downloaded archive and local deployment settings stay outside Git | T2, T3 |
| R3, R4, R13, R14, deployment portion of AC10 | Reproducible pilot coordinates, deployment runbook and standalone live Sanremo archive check | T1, T3, T4 |

## Deployment inputs

| Input | Owner and effect |
| --- | --- |
| Ubuntu runtime and archive source | The operator supplied an x86-64 AMD EPYC-Rome VM and 116 GiB available on its root filesystem. Confirm space on the actual staging filesystem before copying. The runbook uses public Open-Meteo Open Data. A compatible existing archive can use the same local paths and verification. |
| Connection from macOS | The pilot uses `https://meteo.tuks.cz`. The standalone runbook documents loopback with an SSH tunnel or an explicit private interface. |

## T1 — Confirm the image and ERA5 file layout

- [x] `T1` Confirm the image and its data root for `T2`. Verify the archive inventory and sync recipe for `T3`.

**Entry** · Published image metadata, pinned source and the Open Data inventory. **Size** · M. **Targets** · Results in this plan, then the T2 and T3 configuration and documentation.

- [x] `T1-AC1` Verify the official `ghcr.io/open-meteo/open-meteo:1.9.0` image and record the selected platform, CPU flags, digests, source revision, user, serving command, port and data root. See [T1 evidence](#t1-evidence) for the registry and image layer inspection.
- [x] `T1-AC2` Record stable IDs and sourced coordinates for Nice, Sanremo and Genoa. Trace the pinned source for all six daily fields, terrain and boundary reads. See [T1 evidence](#t1-evidence) for the files and [pilot CSV](../../open_meteo_deployment/README.md#record-the-smoke-checks) for the coordinates.
- [x] `T1-V1` Record the pinned-source sync command and Open Data inventory, including required relative paths, chunk ranges, transfer size and the extra temperature boundary chunk. The inventory and source trace are in [T1 evidence](#t1-evidence).
- [x] `T1-V2` Check coverage at both ends of 2025 against the live archive. Both Sanremo windows passed. See [live response evidence](#handoff).

The pinned source and Open Data inventory establish the expected archive layout. The live response checks establish whether the deployed archive covers the requested dates and fields.

### T1 evidence

GHCR image inspection and the public S3 object listing were run on 2026-12-15.
The deployment uses the amd64 digest directly. The image config reports
`openmeteo:openmeteo`, working directory `/app`, volume `/app/data` and
`./openmeteo-api serve --env production --hostname 0.0.0.0 --port 8080`.
The verified amd64 user-creation layer records UID and GID `999:999`. The
image does not set `REMOTE_DATA_DIRECTORY`. The application defaults to
`./data/`. The supplied EPYC-Rome VM reports `avx`, `avx2`, `bmi1`,
`bmi2`, `fma`, `f16c` and `sse4_2`, consistent with the image's x86
Skylake build target. [Registry package](https://github.com/open-meteo/open-meteo/pkgs/container/open-meteo) ·
[Dockerfile](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Dockerfile) ·
[Build flags](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Package.swift) ·
[Data directory configuration](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/configure.swift#L53-L82)

| Image metadata | Value |
| --- | --- |
| OCI index | `sha256:21cefce398ff1278df10818c66913846828c41b870bec068f132f9622e5263da` |
| Linux amd64 | `sha256:b0834b10ae23544af72de6c7f296e86b37afd6b0906ca51523e0ba1da06d7fa3` |
| Linux arm64 | `sha256:156ea2d8c8af06fedf97a9365c36b2e8958ef1db337f72c6b36b2b39bf21f446` |
| Source revision from both image configs | `7baab4b1dcc61889a48df6052d2818ffb66e2de0` |

The archive controller gives hourly deterministic `copernicus_era5` priority
and can fill raw data gaps with `copernicus_era5_ensemble` if present. The
pilot stages the deterministic fields and checks them for complete coverage.
`copernicus_era5_daily` is used by a climate reader and the public bucket had
no entries under that prefix. Temperature mean reads hourly
`temperature_2m` and min/max derive interval extrema from it. Precipitation
sums hourly `precipitation`, and sunshine sums hourly durations calculated
from raw `direct_radiation`. Those sums use UTC hours 00–23. Daylight is
computed from the date and solar geometry. [Archive model dispatch](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/ForecastapiController.swift#L1325-L1334) ·
[Daily aggregation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/GenericDailyCalculator.swift#L78-L134) ·
[Raw direct radiation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/VariableHourly.swift#L1239-L1253) ·
[Sunshine derivation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/VariableHourly.swift#L1680-L1688) ·
[Daylight calculation](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Controllers/ForecastapiController.swift#L632-L637) ·
[Climate reader](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Cmip6/CmipReader.swift#L249-L260)

With the request’s `elevation=nan`, the default land mode resolves to the
nearest cell. The expected deterministic grid points are Nice
`43.75,7.25`, Sanremo `43.75,7.75` and Genoa `44.50,9.00`. The live Tuks sample confirmed the Sanremo result. The Nice and Genoa
values come from the grid calculation. Stage
`static/HSURF.om` to preserve the terrain and sea metadata. The pilot uses
whole-grid objects. [Grid selection](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Domains/Gridable.swift#L89-L113) ·
[ERA5 grid](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Era5/Era5Domain.swift#L136-L147)

All paths below are relative to the mounted archive directory. Object sizes
come from the Open Data S3 inventory. Chunk `956` covers December 19, 2024
through January 8, 2025, and chunk `973` covers December 11–31, 2025. The
temperature extrema read across the endpoints for Hermite interpolation,
so keep `956` at the start and add temperature chunk `974` for
January 1, 2026. A stock `sync --year 2025` overlaps chunks `956`–`973`
and omits `974`. The Compose bootstrap uses Open-Meteo’s native `sync` with explicit object paths and `--year 2025-2026` to include `974` while keeping the request limited to the pilot files. Open-Meteo also selects all objects in the domain’s `static/` directory, which include `HSURF_safe_copy.om`, `meta.json` and `soil_type.om` in the observed listing. The totals below count the required files. The [archive script](../../open_meteo_deployment/archive.sh) checks each required path after sync and can repeat the same check through the read-only serving mount. [Open Data layout](https://github.com/open-meteo/open-data#data-organization) ·
[Year and chunk filter](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Commands/SyncCommand.swift#L703-L730) ·
[Hermite read window](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/Sources/App/Helper/HermiteIntervalExtrema.swift#L50-L58)

| Relative path | Full archive | Boundary sample |
| --- | --- | --- |
| `copernicus_era5/temperature_2m/chunk_<n>.om` | `956`–`974` | `956`, `973`, `974` |
| `copernicus_era5/precipitation/chunk_<n>.om` | `956`–`973` | `956`, `973` |
| `copernicus_era5/direct_radiation/chunk_<n>.om` | `956`–`973` | `956`, `973` |
| `copernicus_era5/static/HSURF.om` | 1 file | 1 file |
| Total | 56 files, 11,418,795,200 bytes | 8 files, 1,463,768,184 bytes |

## T2 — Define the Ubuntu Compose service

- [x] `T2` Deliver a validated Compose definition for the pinned Open-Meteo image.

**Entry** · `T1-AC1` for the image and mount contract. The live archive response is checked in `T4`. **Size** · S. **Targets** · [open_meteo_deployment/compose.yaml](../../open_meteo_deployment/compose.yaml).

- [x] `T2-AC1` Define one `open-meteo` service using the verified image digest, its normal production serving command and `restart: unless-stopped`. Require `OPEN_METEO_DATA_DIR` to point to a pre-existing, absolute Ubuntu host directory, proposed as `/srv/open-meteo/data-2025-v1`. Map that directory to `/app/data` with a read-only bind mount and `create_host_path: false`. Keep remote data access disabled in the serving container. Run the profiled `open-meteo-bootstrap` service with that same image to sync into a separate writable `OPEN_METEO_STAGING_DIR` bind mount. [Docker Compose bind-mount reference](https://docs.docker.com/reference/compose-file/services/#volumes) · [Open-Meteo remote data configuration](https://github.com/open-meteo/open-meteo/blob/7baab4b1dcc61889a48df6052d2818ffb66e2de0/docs/remote-data.md)
- [x] `T2-AC2` Publish container port `8080` on `127.0.0.1:8080` by default. Allow an explicit Ubuntu private interface address and host port through `OPEN_METEO_BIND_ADDRESS` and `OPEN_METEO_PORT`. Limit the documented configurations to loopback or a specific private interface. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [x] `T2-V1` From `open_meteo_deployment/`, render the config using `.version.env` and `.env.open-meteo`. Check the image pin, bind sources and targets, read-only serving mount, `create_host_path: false`, loopback defaults and private address and port override. Render with the bootstrap profile to verify the writable staging bind and script mount. Check that an unset or empty serving path fails interpolation. [Docker Compose config reference](https://docs.docker.com/reference/cli/docker/compose/config/)

## T3 — Document synchronization, rollout and macOS access

- [x] `T3` Deliver copyable operator instructions and the example endpoint setting.

**Entry** · Verified `T1` archive recipe, recorded pilot shortlist and final `T2` configuration names and defaults. **Size** · M. **Targets** · The [deployment runbook](../../open_meteo_deployment/README.md) and its scripts, server and client environment examples, and the root README link.

- [x] `T3-AC1` Document Ubuntu Docker Engine and Compose prerequisites, the server’s local `.env.open-meteo` settings, archive size and staging space, and the host directories the operator populates. Include the verified sync or copy procedure, expected static and dated files, and directory traversal and file read permissions for the image user. Describe retrying an interrupted transfer in staging and checking the expected files and sample before pointing Compose at the staged directory. Keep both serving and staging directories outside the checkout. [Docker Engine setup for Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [x] `T3-AC2` Document Compose validation, image pull, detached startup, status, logs and recreation using the pinned `.version.env` and local `.env.open-meteo` consistently. Preflight the absolute host path, archive readability and bind address before startup. For upgrades, retain the previous Compose configuration and matching archive directory. If the archive check fails, restore that pair, recreate the service and rerun the check. For a failed first deployment, stop the service and retain the staged files for diagnosis and retry.
- [x] `T3-AC3` Give the Mac an SSH tunnel example such as `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 user@ubuntu-host` and set `OPEN_METEO_BASE_URL=http://127.0.0.1:8080` in the credential-free `.env.example`. Explain how the Ubuntu published port maps to the tunnel target and the Mac local port to the base URL. For direct private access, document the explicit Ubuntu bind address, a Mac-reachable private network, access restrictions that account for Docker’s firewall rules, and the matching Mac base URL. Cover Docker’s loopback publishing caveat on Engine versions older than 28.0.0. Export the base URL in the Mac shell for the smoke request. It contains the scheme, host and optional port. The client appends `/v1/archive`. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) · [Docker firewall behavior](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [x] `T3-V1` Walk through the runbook from a fresh checkout through Compose config and Mac endpoint setup. Check the variables and paths, that Git ignores the local dotenv files, and that the documented archive directories are outside the checkout. Verify both `.env.example` files contain no credentials and that `.version.env` pins the same image as the deployment reference. Check the final diff with `git diff --check`.
- [x] `T3-V2` Put the `T1-AC2` shortlist in the runbook as copyable CSV. Use its Sanremo row in [smoke.sh](../../open_meteo_deployment/smoke.sh) with finite connection and request timeouts and the T4 query parameters. Document how to see the HTTP status, inspect the response body and apply the T4 checks. Check compatibility with Ubuntu and macOS. Walk through a complete response, a connection failure, an HTTP error and a successful response with gaps using controlled responses or the `T1-V2` sample where applicable. Reuse this request contract in the later CLI diagnostic. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

## T4 — Verify the live archive endpoint from macOS

- [x] `T4` Establish archive readiness on the operator’s deployment before the pilot import.

**Entry** · `CP1` and a reachable archive base URL. **Size** · S. **Target** · Record client-side acceptance evidence in this plan.

- [x] `T4-AC1` Run the Sanremo CLI diagnostic from macOS against `OPEN_METEO_BASE_URL=https://meteo.tuks.cz` using normal HTTPS certificate verification. Require complete results for January 1 and December 29–31, 2025.
- [x] `T4-AC2` Request `/v1/archive` with `models=era5`, `timezone=UTC`, `elevation=nan`, all six fields in `daily`, and an inclusive Sanremo sample of December 29–31, 2025. Require a successful HTTP status, a valid JSON response with finite returned coordinates in latitude/longitude range, zero `utc_offset_seconds` and every requested date exactly once in order in `daily.time`. Each field must contain three finite numeric observations, in `s` for `sunshine_duration` and `daylight_duration`, `°C` for `temperature_2m_mean`, `temperature_2m_min` and `temperature_2m_max`, and `mm` for `precipitation_sum`. Record requested and returned coordinates, dates, units and valid versus expected days per field. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [x] `T4-V1` Record the configured Tuks archive identity and response coverage. Use the existing CLI fixtures to distinguish request failures, invalid responses and incomplete data. Confirm the full 2025 pilot import and an offline December comparison.

## Handoff

- [x] `CP1` Repository handoff. `T1`–`T3` checks have passed and the runbook gives the operator the exact archive layout, sync commands, smoke request and settings for either private connection. Record the selected image and platform and the Compose version used for configuration validation.
- [x] `CP2` Deployment handoff. Confirm the live Tuks URL in the [pilot workflow](../../README.md#run-the-2025-pilot) and record the endpoint acceptance evidence below.

**CLI pilot** · The [pilot workflow](../../README.md#run-the-2025-pilot) now covers the diagnostic, import, offline comparison and CSV export. The synthetic fixtures and Git ignore check cover AC2–AC9, including retries, interruption recovery, threshold boundaries and incomplete rankings.

**Local verification** · The standalone startup and refresh scripts follow the Tuks production workflow at `eca899a`. Compose `v5.8.1` rendered the pinned image from `.version.env`, read-only serving mount, writable staging mount, loopback defaults and private address and port override. An empty or unset serving path failed interpolation. The existing ignore rules cover local dotenv files and allow both credential-free examples. The pinned amd64 base layer contains `flock`. A substitute for the native binary exercised both archive inventories, repeated syncs, lock contention, sync failure propagation and rejection of empty or missing files. Local HTTP fixtures exercised both Sanremo date windows with real curl and jq in sh and zsh, including complete responses, gaps, unreachable endpoints, HTTP and API errors, invalid JSON, incorrect units and out-of-range coordinates. A fixture with simulated Docker calls exercised initial startup, refresh, failed sync and interrupted archive activation using the standalone scripts.

**Tuks configuration** · The checkout at `eca899a` pins the same amd64 image as this plan, sets the serving archive to `data-2025-v1`, and publishes the archive at `https://meteo.tuks.cz/v1/archive`.

**Live Tuks response** · On 2026-12-16, both Sanremo requests to `https://meteo.tuks.cz/v1/archive` returned HTTP 200. The archive returned grid coordinates `43.75,7.75` for the requested `43.81725,7.77720` and a UTC offset of zero. All six fields matched their expected units and had 1 of 1 valid observations for January 1 and 3 of 3 for December 29–31, 2025. The smoke script used Let’s Encrypt’s Root YR through a temporary CA file. Both date windows also passed on a fresh CLI recheck with standard HTTPX certificate verification.

**Live CLI pilot** · The Sanremo diagnostic passed on 2026-12-16 with standard HTTPX certificate verification. The January 1–December 31, 2025 import wrote 1,095 unique daily rows for Nice, Sanremo and Genoa, with 365 of 365 observations for every field at each location. An equivalent import left the three Parquet files byte-for-byte identical. The offline December report and CSV export showed 31 of 31 days for every metric. With the default sunny-day ranking, Nice and Sanremo tied at 22 days and Genoa had 13. These runs verified the client and cache against the deployed archive.
