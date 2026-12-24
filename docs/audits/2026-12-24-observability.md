# Sunward observability review · 2026-12-24

Baseline `e0f681b`. The console reports coverage, elapsed import time and
optional grid progress. The browser polls job state and counters. A successful
offline comparison produced no stderr. There was no way to separate search
lock waits from weather scans or to inspect a completed run after another
resume. Uvicorn access logging is off. There is no collector or metrics
service. Keep normal output and the existing status and checkpoint schemas.

## Local diagnostic contract

For the local operator, opt into one JSON line per observed boundary on
stderr with `SUNWARD_DIAGNOSTICS=1`. Every other setting disables it.
Events have a UTC completion timestamp, stable event and operation names,
an outcome, severity and monotonic elapsed milliseconds. Expected rejections
and pauses are informational. Incomplete work, conflicts, degraded checks and
invalid recovery are warnings. Failures are errors. Record no exception text or user input.

| Event | Counting point and fields | Operator question |
| --- | --- | --- |
| `sunward.command` | One per dispatched subcommand, from dispatch through return or exception. Include exit code when known. Exclude parsing, help and version. | Did a command finish, fail validation, fail locally, get interrupted or return incomplete weather? |
| `sunward.http` | One per API request through response headers or raised error. Use the matched route template and bounded method, HTTP status when available. Skip successful download status polling and static assets. Include search lock wait, snapshot hit or rebuild, weather scan time and preview coverage when applicable. | Is a slow search waiting on another operation, scanning weather or reusing results? Did a local data failure cause a conflict? |
| `sunward.download` | One per worker invocation, start or resume, through checkpoint or failure. Record the observed state and cumulative written and remaining cell-days. A successful start response only acknowledges submission. | Did work pause, fail or complete? What was left at the last checkpoint? |
| `sunward.recovery` | On startup, report restored or invalid state separately from worker runs. Omit idle state and omit counts on invalid recovery. | Is manual resume possible or is a new preview needed? |

Use the server's random job ID for control and worker correlation only when
it has the generated format. Never log result keys or approval tokens.
Aggregate archive request attempts, retries, timeouts, transport and HTTP
errors and request time within one command or worker run. Backoff counts
towards overall elapsed time only. No per-attempt, per-cell or per-row events.
Explicit retries and restarts are separate runs of one job. Do not sum
cumulative progress snapshots. No sampling within the stated scope. Writes
are best effort with no queue, automatic retention or export. Missing records
are inconclusive, including on forced exit or sink failure.

## Reading the signals

The local operator owns capture and cleanup. Follow the
[README procedure](../../README.md#local-diagnostics) for the download query,
mitigations and escalation. Keep job IDs local to the investigation. The
first completion for a job can arrive before the HTTP acknowledgement.
Join by ID, never by line order alone. Pause and discard responses describe
the request. Only start, automatic open and resume attach the launched job ID.
The browser's existing status retains cumulative attempts across resumes.

- `attempts` counts calls to the archive client. `retries` counts additional
  calls after transient failures. `timeouts` and other `transport_errors`
  are separate. `http_errors` counts non-success responses. `archive_ms`
  sums request time including body transfer, excluding backoff and decoding.
  A valid HTTP response can still leave weather missing. Read the CLI summary
  or worker outcome. A zero attempt count is consistent with offline reuse.
- `cached` and `missing` describe the preview in unique cell-days. `written`
  and `remaining` track only the originally missing days, including those
  satisfied by another writer before resume. Progress reflects the worker's
  last view. A replacement can precede a failed checkpoint. Recheck coverage.
- API validation and origin rejections retain their HTTP status. Early
  rejection has operation `unmatched`. A 409 can be a normal `conflict`
  or a storage `failed` event with cause `workspace`, `weather` or
  `filesystem`. A failed Sanremo coverage probe retains HTTP 200 and
  reports `degraded`. Unhandled exceptions can lack a status or cause.
  Timings exclude body streaming and browser rendering.

## Follow-up contract at `01817c4`

The local operator needs to distinguish archive trouble from contention,
invalid local inputs and failed writes, and to know what a rerun can reuse.
Keep the four event types, opt-in switch, completion boundaries and severity
rules above. Extend the existing summaries without logging individual tiles,
paths, identities from requests, error messages or locations.

| Summary | Interpretation and response |
| --- | --- |
| `sunward.command` | A busy import writer is a `conflict` with cause `lock`. Incompatible import metadata is a rejection with cause `binding`. Both retain exit 2. On `import-grid`, report integer `expected_cells`, `cached_cells` and `complete_cells` from the last progress snapshot, starting after the cache scan. Complete includes cached. On interruption the current tile can have additional writes. Rerun the same scope to check. Absent counts mean the scan did not report. |
| `sunward.http` | Identify failures to load local catalogue data, validate a dataset binding or read weather as `failed` with cause `catalogue`, `binding` or `weather`. Keep HTTP status and body unchanged. A stale result key remains a conflict. Include `weather_ms` on detail reads as well as result scans, including failed reads. |
| `sunward.download` | Distinguish `publish` (write or verify measurements) and `checkpoint` (save progress) from `transfer`. If a write fails after a retry, retain the retry in live status. After restart the journal supplies only previously saved counts. |
| `sunward.recovery` | For invalid recovery, distinguish reading the journal (`checkpoint`) from checking the approved scope against the cache (`coverage`). Keep unknown counts absent. |

For both HTTP readers and download workers, `wait_ms` sums monotonic
milliseconds spent acquiring the publication lock within that operation.
Omit it when there was no acquisition. Multiple snapshot checks can
contribute to one request. A high value warrants checking for a concurrent
search or publication before retrying.

The README download filter still works. No repository consumer depends
on the old failure buckets. When comparing older captures, account for
busy writers previously grouped under `input`, data errors under
`conflict` and mid-run local write errors under `transfer`. Filter by
operation when comparing timings across versions.

## Original module record

Paths are relative to `src/sunward`. **Changed** marks the implementation
diff. Other rows explain where an existing signal or its caller answers the
question. Logging inside data loops would repeat events and expose inputs.

| Module | Decision |
| --- | --- |
| `__init__.py` | Keep package import silent. The process owner chooses capture. |
| `adapters/__init__.py` | Keep the adapter namespace independent of logging configuration. |
| `adapters/inbound/__init__.py` | No shared startup event. CLI and HTTP have distinct lifetimes. |
| `adapters/inbound/cli/__init__.py` | Importing commands performs no work to count. |
| `adapters/inbound/cli/__main__.py` | **Changed** Count dispatch once through exit, validation, interruption or failure. |
| `adapters/inbound/cli/commands.py` | **Changed** Use the registered subcommand name. Keep JSON summaries and optional grid progress. |
| `adapters/inbound/cli/report.py` | Keep missing inputs and coverage in the report. Exclude row names and export paths. |
| `adapters/inbound/web/__init__.py` | Keep import independent of server startup. |
| `adapters/inbound/web/app.py` | **Changed** Capture API duration, template, outcome and handled storage failures around the origin guard. |
| `adapters/inbound/web/calendar.py` | Preview status and validation already surface at the route. Omit selected dates. |
| `adapters/inbound/web/downloads.py` | **Changed** Register controls with the full route prefix so successful status polls can be suppressed reliably. |
| `adapters/inbound/web/map.py` | Use request duration and status. Exclude viewport coordinates and result keys. |
| `adapters/inbound/web/personal.py` | Keep favourites, saved queries and payloads out of diagnostics. Use route and method. |
| `adapters/inbound/web/results.py` | Use request status for invalid filters and expired snapshots. Search timings belong to the shared use case. |
| `bootstrap/__init__.py` | Composition imports do not start a server. |
| `bootstrap/explorer.py` | **Changed** Distinguish an unavailable coverage check from an ordinary cache miss. Keep access logging disabled. |
| `diagnostics.py` | **Changed** New opt-in context, monotonic timing, job ID format check and local JSON writer. No root logger changes. |
| `features/__init__.py` | No feature lifecycle or independent stream to instrument. |
| `features/climate/__init__.py` | No climate import side effects or archive traffic. |
| `features/climate/adapters/__init__.py` | Keep provider wiring free of network logging. |
| `features/climate/adapters/analysis.py` | Use command duration and existing coverage columns for local scans. Exclude SQL and rows. |
| `features/climate/adapters/archive.py` | **Changed** Count requests and retry decisions separately and aggregate time and error categories for the caller. |
| `features/climate/adapters/cache.py` | Surface writer lock, binding and publication failures through the owning workflow. Avoid file-level events. |
| `features/climate/adapters/geonames.py` | Keep matching evidence in the catalogue. Exclude coordinates, file names and per-place events. |
| `features/climate/adapters/history.py` | Window completeness and unavailable metrics already appear in the report. |
| `features/climate/adapters/shortlist.py` | Use dispatch rejection for bad inputs and aliases. Keep paths out of the event. |
| `features/climate/adapters/towns.py` | Export evidence already explains assignments. Use command status for failure. |
| `features/climate/application.py` | Keep location status, tile progress and cache counts. Count network attempts at the client. |
| `features/climate/domain.py` | Preserve validation and coverage results without logging individual observations. |
| `features/climate/grid.py` | Coordinate conversions are internal calculations. Callers handle rejected cells. |
| `features/explorer/__init__.py` | No cache or workspace opens on import. |
| `features/explorer/adapters/__init__.py` | Worker startup belongs to explicit job construction. |
| `features/explorer/adapters/catalogue.py` | Keep provenance and withheld assignments in result metadata. Exclude town identities. |
| `features/explorer/adapters/checks.py` | Preserve independent verification counts in details. Avoid per-date logs. |
| `features/explorer/adapters/downloads.py` | **Changed** Attach validated coverage counts to preview and open requests before issuing a private token. |
| `features/explorer/adapters/gaps.py` | Use the deduplicated plan at its consumer. Avoid counting internal rechecks as new previews. |
| `features/explorer/adapters/jobs.py` | **Changed** Correlate submission, worker outcome, failure stage and restart with the existing job identity. |
| `features/explorer/adapters/journal.py` | Keep the durable checkpoint as the recovery source. The worker reports restore failures without journal contents. |
| `features/explorer/adapters/study.py` | **Changed** Measure a fresh observation scan including failed reads. Omit scan time for retained observations. |
| `features/explorer/adapters/weather.py` | Time the whole scan at its caller. Avoid repeating timings per database batch or metric. |
| `features/explorer/adapters/workspace.py` | Identify SQLite failures at the HTTP handler. Preserve private values and migration data locally. |
| `features/explorer/application.py` | **Changed** Separate publication lock wait from snapshot reuse or rebuild for result requests. |
| `features/explorer/domain/__init__.py` | Keep geography selection pure. Do not retain location filters. |
| `features/explorer/domain/calendar.py` | Existing preview explains skipped dates and incomplete ranges. |
| `features/explorer/domain/measures.py` | Definitions and unavailable inputs already accompany measures. |
| `features/explorer/domain/scoring.py` | Preserve eligibility and rule evidence in results without exposing preferences in logs. |
| `features/explorer/domain/statistics.py` | Keep sample counts and ties in summaries. Avoid logging every aggregate. |
| `shared_kernel/__init__.py` | No shared domain instrumentation or provider dependency. |

## Original local verification

Implemented and verified locally on Python 3.13.15. The module list matches
all 47 original Python modules plus the new diagnostics module. The 11
changed rows match the source diff from `e0f681b` through `84242ef`.

| Scenario and expectation | Observed |
| --- | --- |
| `make quality` and the commit gate must preserve existing contracts. | Passed. Ruff, ty, five import contracts and 252 tests, including 11 [capture tests](../../tests/unit/test_diagnostics.py). Coverage including branches was 96.12%. |
| Offline CLI dispatch should produce one event regardless of row count, with unchanged reports and exit codes. | Passed. The README comparison returned success with zero attempts. A 100-row fixture produced identical stdout and no events for unset or `yes`. Input and filesystem failures retained exit 2. |
| Mock archive errors must remain distinct from final outcomes. | Passed. A mixed import had four calls, two retries, one timeout and two HTTP errors in one incomplete event. A connection error followed by success yielded one successful command. Keyboard interruption propagated after one cancelled event. A broken stderr write preserved success. |
| Concurrent API calls must isolate fields and hide sensitive values. | Passed. Verified route templates, early rejection, handled storage errors, degraded coverage, propagated exceptions and omission of synthetic inputs, result keys, approval tokens and malformed job IDs. Invalid recovery omitted unknown counts. |
| Worker outcomes should reconcile with state across restart and resume. | Passed. Three timeouts produced one failed run. Recovery reported paused. Two resumes wrote one day each and finished both days with five total attempts. Also verified explicit pause, invalid recovery and a lock failure despite HTTP success. |
| Chromium should retain the download workflow with capture enabled. | Passed all eight controlled tests. Applied the README jq expression to the server lines after stripping the test runner prefix. One ID linked a failed start (3 attempts, 2 retries, 31 days left) and a completed resume (1 attempt, 0 retries, 0 left). |
| Installed explorer should suppress successful polling and close cleanly. | Passed on an isolated loopback port and temporary cache and workspace. One status read, one download poll and Control-C yielded a status event and an explorer completion with exit 0. |
| Offline December replay should show reuse and avoid network calls. | All seven checks passed on 30,401 cells and 77,099 towns. Captured 347 events including 340 searches (334 hits, 6 rebuilds, 4 scans). The first search took 10,668 ms including 9,424 ms of weather work. Its repeat took 9 ms without a scan. |
| A small overhead probe should retain responses and emit one line per enabled search. | Passed. Alternating batches of warm two-town requests via the in-process HTTP client produced 400 identical responses per setting and 400 lines total (84,759 bytes). Median and p95 were 0.810 and 0.917 ms disabled, 0.825 and 0.890 ms enabled. |

The probe used an in-memory stream. Its timings describe one local run.
They do not estimate the cost of a slow terminal or a full pipe. There is
no independent drop counter. No live archive fetch, external telemetry
service, alert delivery or deployment was exercised.

## Follow-up review and evidence

The follow-up covers the 48 modules at `01817c4` and the bundled client
that reads transfer progress. It uses the [accepted explorer
requirements](../specs/interactive-climate-explorer-mvp-spec.md#weather-retrieval-and-saved-work)
and the [interface audit](2026-12-24-api-and-interface-design.md).
The original module record above describes the first pass.

### Ownership and compatibility

Keep the single local worker. A separate service would need another
deployment and a way to coordinate approval and cache access. It would
be worth reconsidering if downloads must continue after the explorer
exits. Current recovery requires an explicit resume. Startup still pays
for validating the journal and rescanning the approved coverage.

- The new [download policy](../../src/sunward/features/explorer/domain/downloads.py)
  owns scope, automatic retrieval, estimates and containment. Its types
  retain their fields and remain available through the existing adapter
  imports. The climate slice supplies native cell and UTC period semantics.
  The explorer still uses the climate Parquet and HTTP adapters directly
  at its storage and transfer boundaries. The domain needs neither driver.
- The worker holds the dataset lock across revalidation, journal changes
  and publication. A stale explorer used to overwrite or discard a newer
  checkpoint. It now compares the last observed progress bytes under
  the lock before replacing or clearing the approval. Restart the stale
  explorer on conflict. This assumes cooperating writers. The two journal
  files remain separate atomic replacements. A torn identity still
  invalidates recovery. Repeated cell-days in batches also invalidate it,
  even when totals balance. Valid version 1 records need no migration.
- The browser uses job state and counters. Human messages can change.
  New records and browser progress omit raw provider and local exception
  text. Old journal messages are ignored on restore. Existing files are
  left intact until a normal checkpoint or discard. Invalid cell catalogues
  now return a recovery hint without the local CSV path.
- A saved search could change version between the HTTP compatibility
  check and the write. SQLite now holds a write transaction while the
  adapter checks the current payload and writes by kind and ID. An
  unsupported version still returns 409 and survives the edit attempt.
  Concurrent supported edits retain last-writer-wins behavior. No schema,
  CLI output format, transport or deployment change is required.

### Checks on macOS and Python 3.13.15

| Check | Result |
| --- | --- |
| Synthetic CLI and worker failures | Before the fix a busy writer reported input rejection. Publication and checkpoint failures both reported transfer. A retry followed by a failed write showed zero retries in live status. The [capture tests](../../tests/unit/test_diagnostics.py) now verify separate causes, two attempts and one retry, interruption, cache reuse, redaction and unchanged exit codes. |
| Restart and competing writers | Temporary Parquet and journal tests rejected overlapping batches and stale start and discard attempts. A fresh reader saw the newer job. An independent SQLite connection received `SQLITE_BUSY` during version validation. A simulated intervening upgrade returned 409 and preserved the newer payload. |
| Chromium on loopback | All eight controlled tests passed with the production build. Verified keyboard resume with a delayed status reply, labelled progress and panel width at 390 and 1280 pixels. Launch checks at 390 and 1440 pixels target the header status separately from transfer announcements. No screen-reader or physical-device test. |
| README filter | Applied the documented jq expression after removing the Playwright server prefix. One job produced an archive failure with three attempts, two retries and 31 days remaining, then a completed resume with one attempt and zero remaining. The offline README comparison reported success with zero attempts. |
| Offline December replay | All seven checks in `tests/replay_december.py` passed using the pinned GeoNames inputs, 77,099 towns and 30,401 cells. Captured 352 records including 340 searches, two town detail reads with both timing fields and five paused recoveries. Archive transport was blocked. No live fetch, deployment or external telemetry service was exercised. |
| Python and web gates | `make quality` passed 264 tests at 96.17% coverage, Ruff, ty and five import contracts. Launch tests now use a temporary cache. Web formatting, type checks, two unit tests and the build passed. Vite warned about dependency directives. |
| Dependency checks | `make deps-audit` reported no known vulnerabilities in audited packages and skipped the local Sunward package. `npm audit` reported zero. No dependencies changed. |

### Measured recovery cost

Constructing `Jobs` with the same local interrupted job took 11.423–11.485
seconds before the scan change (median 11.437) and 8.730–8.972 seconds
after all changes (median 8.961). Each set used three consecutive serial
reads, a fresh worker per read, diagnostics off, the existing filesystem
cache and no transfer. All six returned paused with 946,740 written and
6,592,708 remaining cell-days. These timings describe one machine.

A separate cProfile run attributed about 2.0 seconds to 60 additional
coordinate checks. The explorer now verifies requested and returned IFS
coordinates in the metadata scan and retains the path-to-location mapping
from discovery. [Scan tests](../../tests/unit/test_explorer_gaps.py) bound
the number of validation queries and cover incompatible coordinates outside
the requested period, duplicate dates and inconsistent units. CLI handling
of non-native town coordinates remains separate.
