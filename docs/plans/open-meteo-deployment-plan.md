# Open-Meteo deployment implementation plan

**Requirements basis** · [European Climate Explorer specification](../specs/european-climate-explorer-spec.md), `SUNWARD-SPEC-001` revision 3 at `22c6eee`, and the [pilot brief](../ideas/european-climate-explorer.md).

**Outcome** · A reproducible Docker Compose deployment on Ubuntu that serves the 2025 ERA5 pilot archive from operator-managed files and is reachable from macOS over a private connection. The repository currently has no Compose file and the CLI exposes help and version only.

**Readiness** · Ready to begin `T1`. Image and archive discovery can start with the published sources. `T2` can start once `T1-AC1` establishes the image and mount contract. `T3` needs the verified archive recipe and final Compose settings. `T4` requires `CP1` and the operator’s deployment inputs below.

**Owners** · The repository implementer handles `T1`–`T3`. The operator supplies host and archive details for `T1`, then stages the archive, deploys and records the live checks in `T4`.

The repository deliverables are the Open-Meteo Compose service, a credential-free endpoint example, deployment instructions in the README and any deployment-specific ignore rules. Python diagnostics, import, caches, comparison and export are separate implementation work. Ubuntu provisioning, deployment and archive synchronization belong to the operator.

| Specification | Scope in this plan | Tasks |
| --- | --- | --- |
| R1, AC1 | Compose validation, documented archive mount and operator verification of Mac access | T1, T2, T3, T4 |
| R2 | Example environment file and deployed base URL handoff | T3, T4 |
| R7, deployment portion of AC5 | Downloaded archive and local deployment settings stay outside Git | T2, T3 |
| R3, R4, R13, R14, deployment portion of AC10 | Reproducible pilot coordinates, deployment README and standalone live Sanremo archive check | T1, T3, T4 |

## Open decisions and dependencies

| Input | Owner and effect |
| --- | --- |
| Ubuntu CPU architecture and instruction support, archive source, and available space for serving and staging | The operator confirms these for `T1`. Registry and upstream review can begin immediately. Target image compatibility and transfer feasibility remain open until the host details are known. |
| Exact pilot location IDs and coordinates for Nice, Sanremo and Genoa | The repository implementer records a sourced set in `T1-AC2` for reuse in the README and later pilot CSV. The spec names the cities. The exact points must be known before choosing a regional subset or running a representative archive probe. |
| Ubuntu host, populated archive, and choice of SSH tunnel or private interface | The operator supplies these for `T4`. SSH with the loopback bind is the documented default. |

## T1 — Confirm the image and ERA5 file layout

- [ ] `T1` Confirm the image and its data root for `T2`. Verify the archive inventory and sync recipe for `T3`.

**Entry** · Published image and archive documentation for discovery. Completion also needs a runnable candidate and a compatible small archive sample. **Size** · M. **Targets** · Results in this plan, then the T2 and T3 configuration and documentation.

- [ ] `T1-AC1` Start with the official `ghcr.io/open-meteo/open-meteo:1.9.0` candidate. Confirm the Ubuntu CPU architecture and instruction support. Inspect the manifest and image configuration. Record the multi-platform index digest, the matching platform digest, the source revision, runtime UID/GID, serving command, internal port and data root. The package lists `linux/amd64` and `linux/arm64`. Treat port `8080`, `/app/data` and the `openmeteo` user as expectations to verify against the pinned image. [Registry package](https://github.com/open-meteo/open-meteo/pkgs/container/open-meteo) · [Release 1.9.0](https://github.com/open-meteo/open-meteo/releases/tag/1.9.0) · [Upstream Dockerfile](https://github.com/open-meteo/open-meteo/blob/main/Dockerfile)
- [ ] `T1-AC2` Record one pilot shortlist with stable IDs, sourced coordinates and all three city names. Inventory the OM files and static files the pinned image needs for all six fields across the pilot year. Use the source revision corresponding to the image to trace reads from `copernicus_era5` and `copernicus_era5_daily`, including derived sunshine, computed daylight and default coastal grid selection with `elevation=nan`. Include any boundary chunks needed at either end of 2025. [ERA5 domain mapping](https://github.com/open-meteo/open-meteo/blob/main/Sources/App/Era5/Era5Domain.swift) · [Daily-variable definitions](https://github.com/open-meteo/open-meteo/blob/main/Sources/App/Controllers/VariableDaily.swift) · [ERA5 last-day aggregation fix](https://github.com/open-meteo/open-meteo/pull/2252) · [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [ ] `T1-V1` Run the pinned image’s `sync --help` and inspect the operator’s archive or the Open Data inventory before a full transfer. Record the source, exact copy or sync command, expected relative paths and date or chunk ranges, available disk space and estimated transfer and staging size. Verify what `--year 2025` selects, including any extra boundary files. If using `--bounding-box`, include the cells selected by the API for all three pilot coordinates and check the subset for each location. [Open-Meteo Open Data layout](https://github.com/open-meteo/open-data#data-organization) · [Sync command source](https://github.com/open-meteo/open-meteo/blob/main/Sources/App/Commands/SyncCommand.swift)
- [ ] `T1-V2` Before the full-year transfer, run the pinned image with a minimal representative boundary sample mounted read-only and `REMOTE_DATA_DIRECTORY` unset. Use the image’s normal serving user and an ordinary local host URL. Run the T4 request against December 29–31, 2025, and check January 1, 2025, if the file trace reveals a start boundary dependency. A regional subset also needs a complete sample for Nice and Genoa. Record the actual file paths and response evidence. [Open-Meteo remote data configuration](https://github.com/open-meteo/open-meteo/blob/main/docs/remote-data.md)

If the candidate image, archive inventory or bounded sample cannot establish a compatible local data path, record the failure and the outstanding check. An image or mount incompatibility blocks `T2`. Missing archive, field or transfer evidence blocks completion of `T3` and start of `T4`. The operator can supply a compatible archive from another mirror. Keep the requested ERA5 model and API contract fixed.

## T2 — Define the Ubuntu Compose service

- [ ] `T2` Deliver a validated Compose definition for the pinned Open-Meteo image.

**Entry** · `T1-AC1` for the image and mount contract. The populated read-only smoke check uses the `T1-V2` sample. **Size** · S. **Targets** · Proposed root `compose.yaml` and the existing `.gitignore` if the documented workflow creates any additional repository-local credential paths.

- [ ] `T2-AC1` Define one `open-meteo` service using the verified image digest, its normal production serving command and `restart: unless-stopped`. Require `OPEN_METEO_DATA_DIR` to point to a pre-existing, absolute Ubuntu host directory, proposed as `/srv/open-meteo/data`. Map that directory to `/app/data` with a read-only bind mount and `create_host_path: false`. Keep remote data access disabled in the serving container. Use a separate writable staging path during synchronization. [Docker Compose bind-mount reference](https://docs.docker.com/reference/compose-file/container-spec/#volumes) · [Open-Meteo remote data configuration](https://github.com/open-meteo/open-meteo/blob/main/docs/remote-data.md)
- [ ] `T2-AC2` Publish container port `8080` on `127.0.0.1:8080` by default. Allow an explicit Ubuntu private interface address and host port through `OPEN_METEO_BIND_ADDRESS` and `OPEN_METEO_PORT`. Limit the documented configurations to loopback or a specific private interface. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [ ] `T2-V1` From the repository root, render the config with `docker compose --env-file .env.open-meteo config` and run the same command with `--quiet`. Check the image digest, bind source and target, read-only flag, `create_host_path: false`, loopback default and private address and port override. Verify that an unset or empty data path fails interpolation, with inherited deployment variables cleared for the unset and default cases. On a Docker host, check that a nonexistent bind source fails startup without creating the directory. Then start Compose with the `T1-V2` sample and repeat its local archive request. [Docker Compose config reference](https://docs.docker.com/reference/cli/docker/compose/config/) · [Compose interpolation precedence](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)

## T3 — Document synchronization, rollout and macOS access

- [ ] `T3` Deliver copyable operator instructions and the example endpoint setting.

**Entry** · Verified `T1` archive recipe, recorded pilot shortlist and final `T2` configuration names and defaults. **Size** · M. **Targets** · Existing `README.md`, proposed root `.env.example` and `.gitignore` only if a documented local path needs another rule.

- [ ] `T3-AC1` Document Ubuntu Docker Engine and Compose prerequisites, the server’s local `.env.open-meteo` settings, archive size and staging space, and the host directories the operator populates. Include the verified sync or copy procedure, expected static and dated files, and directory traversal and file read permissions for the image user. Describe retrying an interrupted transfer in staging and checking the expected files and sample before pointing Compose at the staged directory. Keep both serving and staging directories outside the checkout. [Docker Engine setup for Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [ ] `T3-AC2` Document Compose validation, image pull, detached startup, status, logs and recreation using `--env-file .env.open-meteo` consistently. Preflight the absolute host path, archive readability and bind address before startup. For upgrades, retain the previous Compose configuration and matching archive directory. If the archive check fails, restore that pair, recreate the service and rerun the check. For a failed first deployment, stop the service and retain the staged files for diagnosis and retry.
- [ ] `T3-AC3` Give the Mac an SSH tunnel example such as `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 user@ubuntu-host` and set `OPEN_METEO_BASE_URL=http://127.0.0.1:8080` in the credential-free `.env.example`. Explain how the Ubuntu published port maps to the tunnel target and the Mac local port to the base URL. For direct private access, document the explicit Ubuntu bind address, a Mac-reachable private network, access restrictions that account for Docker’s firewall rules, and the matching Mac base URL. Cover Docker’s loopback publishing caveat on Engine versions older than 28.0.0. Export the base URL in the Mac shell for the smoke request. It contains the scheme, host and optional port. The client appends `/v1/archive`. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) · [Docker firewall behavior](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [ ] `T3-V1` Walk through the README from a fresh checkout through Compose config and Mac endpoint setup. Check that the README uses the final variables and paths, that Git ignores `.env` and `.env.open-meteo`, and that the documented archive directories are outside the checkout. Reuse the existing dotenv rules where they cover the workflow. Verify `.env.example` is included in the repository change and contains no credentials. Check the final diff with `git diff --check`.
- [ ] `T3-V2` Put the `T1-AC2` shortlist in the README as copyable CSV. Use its Sanremo row in a standalone `curl --get` request with finite connection and request timeouts and the T4 query parameters. Document how to see the HTTP status, inspect the response body and apply the T4 checks. Check compatibility with Ubuntu and macOS. Walk through a complete response, a connection failure, an HTTP error and a successful response with gaps using controlled responses or the `T1-V2` sample where applicable. Reuse this request contract in the later CLI diagnostic. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)

## T4 — Verify the live Ubuntu deployment from macOS

- [ ] `T4` Establish archive readiness on the operator’s deployment before the pilot import.

**Entry** · `CP1`, an Ubuntu Docker host, a staged and verified 2025 archive, and a private route or SSH tunnel from the Mac. **Size** · S once the archive is staged. **Target** · The operator records deployment evidence with the plan or implementation handoff.

- [ ] `T4-AC1` On Ubuntu, verify the running image against the selected platform digest, check the read-only mount, remote data setting, published address, Compose status and logs, and issue the Sanremo request through the published endpoint. Verify the selected route from the Mac via `OPEN_METEO_BASE_URL`. For direct private access, verify that the published endpoint is reachable only from the intended network. Repeat the Mac request after container recreation to confirm that the mounted archive still serves the sample.
- [ ] `T4-AC2` Request `/v1/archive` with `models=era5`, `timezone=UTC`, `elevation=nan`, all six fields in `daily`, and an inclusive Sanremo sample of December 29–31, 2025. Require a successful HTTP status, a valid JSON response with finite returned coordinates in latitude/longitude range, zero `utc_offset_seconds` and every requested date exactly once in order in `daily.time`. Each field must contain three finite numeric observations, in `s` for `sunshine_duration` and `daylight_duration`, `°C` for `temperature_2m_mean`, `temperature_2m_min` and `temperature_2m_max`, and `mm` for `precipitation_sum`. Record requested and returned coordinates, dates, units and valid versus expected days per field. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [ ] `T4-V1` Record the archive inventory or snapshot identifier and distinguish connection or timeout errors, HTTP or API errors, invalid response contracts, missing observations and a complete response. Check the bind and tunnel for connection failures. Check archive paths, access permissions and boundary files for gaps. On a failed rollout, use the rollback or first-deployment recovery in `T3-AC2`. Keep live acceptance pending until the Mac receives a complete sample before and after recreation.

## Handoff

- [ ] `CP1` Repository handoff. `T1`–`T3` checks have passed and the README gives the operator the exact archive layout, sync commands, smoke request and settings for either private connection. Record the tested image, platform and Compose versions with the results.
- [ ] `CP2` Deployment handoff. The operator has recorded the deployed image and archive, selected private route and complete live Sanremo response from macOS before and after recreation. Carry that endpoint into the CLI pilot workflow.

**Deferred** · CLI configuration, controlled-endpoint import checks in AC2, diagnostic cases in AC3, Parquet cache hygiene in AC5, and the CLI workflow and fixtures in AC10. Run the CLI diagnostic before attempting the full 2025 import. The import checks coverage for all three locations, then the cached data support the December comparison and export.

**Review evidence** · The registry publishes the candidate tag for both Linux architectures. The local Compose CLI reports `v5.8.1` and the existing ignore rules cover the documented dotenv files. Image runtime, archive inventory and live responses remain pending. [Registry package](https://github.com/open-meteo/open-meteo/pkgs/container/open-meteo)
