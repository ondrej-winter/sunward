# Sunward API and interface audit · 2026-12-24

Reviewed all 47 modules under `src/sunward` against the working tree at
`bc15ac4`. The [CLI](../../README.md), [pilot](../specs/european-climate-explorer-spec.md),
[historical comparison and discovery rules](../specs/european-climate-explorer-follow-on.md)
and [accepted interactive MVP](../specs/interactive-climate-explorer-mvp-spec.md)
define the supported workflows. The wider product proposal is outside this review.

## Consumers and compatibility

| Boundary | Caller and trust boundary | Decision and recovery |
| --- | --- | --- |
| Console and exports | Operators, local scripts and downstream CSV readers supply arguments, environment and files. | Compatible for documented calls. Keep the existing success, incomplete import and usage exit codes (0, 1, 2). Correct aliases, invalid settings or inconsistent evidence before retrying. Check the exit code even after receiving output. Multi-file exports are sequential. |
| Archive and weather data | CLI and explorer use the same local dataset. Remote JSON and persisted metadata need validation. | Existing ERA5 and IFS formats stay readable. Unknown or contradictory bindings fail closed. Restore matching metadata or use a separate dataset. Per-location publication is atomic. Earlier successful locations survive later failures. |
| Local HTTP | The bundled browser and Python process ship together. Host checks protect reads and writes. Mutations also require the configured Origin. | Compatible with the bundled client. Unknown search, preview, viewport and defaults fields can no longer silently change the request. Correct invalid fields on 422. For 409 inspect `detail`, fix local data or refresh stale results, then request a new preview if needed. No automatic replay of a start token. |
| Personal data | Local SQLite stores versioned searches, opaque source metadata, favourites and exclusions. | Existing supported records remain editable. Unknown nested search controls make an existing record unsupported. It stays listed and cannot be overwritten by this editor. Explicit removal remains possible. No schema migration. |
| Recovery | One local worker consumes a user-approved plan. The CLI shares its dataset lock. | A pause takes effect between requests and preserves published days. Resume checks the original scope against the cache. Discard invalid recovery state and preview again. This leaves weather intact. |
| Python | In-tree adapters, scripts and tests call the feature modules. | Internal interfaces. External scripts that relied on ignored inputs, malformed records or exact error prose may need changes. No independent client inventory or compatibility claim. |

## Module record

Paths are relative to `src/sunward`. **Fixed** identifies changes made here.
**Kept** records a checked contract with no material defect found. Test names
refer to modules under `tests/unit` unless a different path is given.

| Module | Consumer, observation and outcome | Evidence |
| --- | --- | --- |
| `__init__.py` | Kept package import free of configuration and I/O. | CLI import |
| `adapters/__init__.py` | Kept namespace free of provider exports. | Import contracts |
| `adapters/inbound/__init__.py` | Kept CLI and server registration separate. | Import contracts |
| `adapters/inbound/cli/__init__.py` | Kept entry point in the module named by pyproject. | test_cli |
| `adapters/inbound/cli/__main__.py` | **Fixed** file errors escaping the command dispatcher. Retained no-argument success and parser diagnostics. | test_cli, test_pilot_failures |
| `adapters/inbound/cli/commands.py` | **Fixed** both comparisons allowing the input to be truncated by the export. Check before rendering. | test_pilot_failures |
| `adapters/inbound/cli/report.py` | Kept units, rank exclusions, ties, reliability rows and IFS provenance consumed by the shortlist command. | test_history_cli, test_ifs_grid |
| `adapters/inbound/web/__init__.py` | Kept import independent of server startup. | test_explorer_web |
| `adapters/inbound/web/app.py` | **Fixed** uncaught storage failures and raw database errors. Centralized error responses while retaining origin checks and no-store API responses. | test_explorer_web, test_explorer_results |
| `adapters/inbound/web/calendar.py` | **Fixed** ignored misspelled date controls. Preview and applied searches share the parser. | test_explorer_results |
| `adapters/inbound/web/downloads.py` | **Fixed** inconsistent storage error handling across controls. Retained explicit town open and single-use start. | test_explorer_results, web/e2e/downloads.spec.ts |
| `adapters/inbound/web/map.py` | **Fixed** ignored viewport options and unchecked cell parsing. Kept bounded layers and shared-cell counts. | test_explorer_results |
| `adapters/inbound/web/personal.py` | **Fixed** silent loss of unsupported nested settings during an edit. Check support on both listing and replacement. | test_explorer_results, web/e2e/personal.spec.ts |
| `adapters/inbound/web/results.py` | **Fixed** ignored filters and nested metric or rule keys. Retained repeated values, explicit empty exclusions and page ordering. | test_explorer_results, test_explorer_geography |
| `bootstrap/__init__.py` | Kept composition opt-in. Importing the package opens no browser. | test_explorer_web |
| `bootstrap/explorer.py` | **Fixed** invalid fixed ports and snapshot dates reaching startup. Port 80 uses the browser's canonical HTTP origin. | test_explorer_web |
| `features/__init__.py` | Kept feature namespaces independent. | Import contracts |
| `features/climate/__init__.py` | Kept documentation-only initializer. | Import contracts |
| `features/climate/adapters/__init__.py` | Kept adapter imports explicit. | Import contracts |
| `features/climate/adapters/analysis.py` | Kept dataset-wide ERA5 cell sharing, metric-specific day coverage, complete-only ranks and bounded historical scans. | test_archive_cli, test_history_cli |
| `features/climate/adapters/archive.py` | **Fixed** invalid endpoint ports and non-finite metadata leaking into JSON. Preserve usable fields and hourly extrema on unaffected days. | test_pilot_failures, test_ifs_archive |
| `features/climate/adapters/cache.py` | **Fixed** malformed bindings causing exceptions or being labelled ERA5. Retained unmarked ERA5 and legacy IFS handling. | test_pilot_failures, test_ifs_archive |
| `features/climate/adapters/geonames.py` | **Fixed** short records and missing or broken ZIP inputs escaping validation. Read tab-delimited text with literal quotes. | test_explorer_geography, scripts/probe_geonames_cells.py |
| `features/climate/adapters/history.py` | Kept trailing window order, January winter labels and zero-winter unavailability. | test_history_cli |
| `features/climate/adapters/shortlist.py` | **Fixed** collisions including hard links. Kept four-column input and unique IDs. | test_pilot_failures |
| `features/climate/adapters/towns.py` | **Fixed** contradictory verification counts, duplicate columns, ambiguous IFS sources and output aliases. Retained evidence per candidate and rank ties. | test_town_shortlist, test_ifs_grid |
| `features/climate/application.py` | Kept partial success, provenance conflict status, bounded tiles and resume progress. | test_grid_import, test_ifs_grid |
| `features/climate/domain.py` | Kept inclusive dates, finite numeric values, validated thresholds and independent coverage. | test_pilot_failures |
| `features/climate/grid.py` | **Fixed** invalid native IDs reaching arithmetic. Share canonical decoding between map and recovery. | test_ifs_grid, test_explorer_jobs |
| `features/explorer/__init__.py` | Kept imports free of cache and workspace reads. | Import contracts |
| `features/explorer/adapters/__init__.py` | Kept concrete worker creation in bootstrap. | Import contracts |
| `features/explorer/adapters/catalogue.py` | **Fixed** duplicate identities, invalid points, conflicting assignments and unsupported snapshot dating. Only pinned hashes establish the December vintage automatically. | test_explorer_geography, test_explorer_results |
| `features/explorer/adapters/checks.py` | **Fixed** malformed units or non-finite observations qualifying as independent evidence. Keep mismatched cells separate from dates verified. | test_explorer_results |
| `features/explorer/adapters/downloads.py` | Kept four pending proposals, decline, expiry, generation checks and coverage revalidation before consumption. | test_explorer_gaps |
| `features/explorer/adapters/gaps.py` | **Fixed** invalid IDs, malformed units and non-finite observations during coverage checks. Kept shared-day deduplication and 20-cell, 366-day bounds. | test_explorer_gaps |
| `features/explorer/adapters/jobs.py` | **Fixed** double counting failed days as queued on restore and losing completed scope details. Read progress with its matching approval. | test_explorer_jobs |
| `features/explorer/adapters/journal.py` | **Fixed** broken dates, absent source identity and inconsistent work totals reaching restart. Reject damaged checkpoints before resume. | test_explorer_jobs |
| `features/explorer/adapters/study.py` | **Fixed** stale catalogue metadata after scope changes. Retained independent reference and withheld assignments. | test_explorer_results, tests/replay_december.py |
| `features/explorer/adapters/weather.py` | Kept bound thresholds, independent input coverage and period-local gloomy runs. Uses the shared checked scan. | test_explorer_measures |
| `features/explorer/adapters/workspace.py` | **Fixed** malformed stored exclusions being interpreted as country lists. Explicit replacement recovers the preference. | test_explorer_workspace |
| `features/explorer/application.py` | Kept generation checks on publication, paging and detail. Expired keys require refresh. | test_explorer_results |
| `features/explorer/domain/__init__.py` | Kept exclusions ahead of candidate countries and inclusive point bounds before grouping. | test_explorer_geography |
| `features/explorer/domain/calendar.py` | Kept UTC limits, skip evidence for leap dates and continuous cross-year stays. | test_explorer_calendar |
| `features/explorer/domain/measures.py` | Kept definition versions and explicit conditions in display units. | test_explorer_measures |
| `features/explorer/domain/scoring.py` | Kept mandatory precedence, paired reference rules and separate-month upper bounds. | test_explorer_scoring, test_explorer_months |
| `features/explorer/domain/statistics.py` | Kept equal occurrence weighting, partial sample counts, population deviation and tied extrema. | test_explorer_statistics |
| `shared_kernel/__init__.py` | Kept shared namespace free of feature dependencies. | Import contracts |

## Verification and limits

- Compared the module rows and the **Fixed** subset with the Python files and
  the source diff from `bc15ac4`. All 47 paths occur once. 22 changed and
  25 retained their interfaces and implementations.
- Sunward 0.1.0 on Python 3.13.15 passed `make quality` with 241 tests and
  95.84% coverage including branches. Ruff, ty and all five import contracts
  passed. The installed command reported its version and all seven subcommands.
- The production browser build, TypeScript check and two component tests
  passed. Chromium passed eight controlled tests. The December study run
  passed 18 of 19 on the first attempt. The January decline scenario timed
  out waiting for coverage controls during concurrent replay, then passed
  alone in 53.7 seconds with unchanged timeouts.
- The seven offline December replay checks exercised the existing study,
  including CLI output, list paging, the reference, weighted ranks and map
  summaries. The study has 77,099 matched towns and 30,401 cells.
- Archive error, pause, recovery and retry checks used fixtures. No live
  archive calls, live map checks, new bulk imports or full January recovery
  rehearsal. The full GeoNames source files were unavailable. Geography
  checks used synthetic ZIPs and the original restricted December export.
  No compatibility evidence for independently modified clients.
