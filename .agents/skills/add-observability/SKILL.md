---
name: add-observability
description: Use existing telemetry or add logs, metrics, traces, profiles, dashboards, alerts, and runbooks to answer an operational question about a workflow. Verify what the operator can observe.
metadata:
  version: "1.5.0"
  last-verified: "2026-12-07T20:27:53Z"
---

# Add Observability

Make runtime behavior diagnosable and operationally useful with the smallest safe
set of logs, metrics, traces, profiles, dashboards, alerts, or runbook notes.

## Execution boundary

Inspect the source or configuration that owns an instrumentation change. With
runtime access alone, you can query existing signals or capture a profile. With
design inputs alone, produce a contract or review grounded in those inputs.

Verify a local log or profile where it is captured. Verify an exported signal
through its configured consumer. For documentation, review the instructions and
queries and identify any unexecuted steps. If an implementation request lacks
runtime or backend access, complete the source change and available local checks.
Label the result **implemented, verification incomplete** and name the missing
check and access.

## When to use this skill

Use this skill when you need to:

- add or improve runtime signals around a meaningful workflow
- make success, failure, latency, load, retries, saturation, or resource use
  measurable
- correlate activity across requests, jobs, queues, processes, or services
- create or revise an operational dashboard, alert, or troubleshooting path
- profile a representative workload to gather diagnostic evidence

Use `performance-optimization` when the goal is to fix a measured bottleneck. Use
`debugging-and-error-recovery` when an active failure first needs reproduction
and root-cause repair. When `shipping-and-launch` needs a signal for a release
gate, give the release owner the query and any outstanding checks. For an
executed query, include its environment and result. The release owner makes
the rollout decision. Consult `security-and-hardening` when telemetry changes
sensitive-data collection, retention, access, or trust boundaries.

## Steps

### 1. Define the operational question and response

Identify the workflow, who needs the signal, the question it must answer, and the
action that follows the answer. Examples include:

- Are users completing `<workflow>` successfully?
- Which dependency or processing stage accounts for slow requests?
- Are retries recovering transient failures or amplifying load?
- Is queue age or resource saturation approaching an operational limit?

Define the relevant outcomes, including success, expected rejection, failure,
timeout, cancellation, retry, and partial completion where applicable. Prefer no
new permanent signal when there is no concrete diagnostic, operational, product,
or compliance use for it.

### 2. Inspect the existing observability path

Before designing instrumentation, inspect the repository and runtime conventions
for:

- established loggers, metric clients, tracing APIs, profilers, and semantic names
- automatic instrumentation and existing middleware or boundary hooks
- correlation and context-propagation mechanisms
- exporters, collectors, ingestion paths, dashboards, alerts, and runbooks
- environment-specific configuration, sampling, retention, access, and cost limits
- tests or local tools used to capture and inspect telemetry

Try the operator's query or capture against a known case in the relevant
environment when access permits. If the existing signal answers the question,
deliver the evidence or update the requested dashboard, alert, or runbook.
Otherwise identify the first gap between the workflow and the consumer. A
wrong query, a missing export, and a missing measurement need different fixes.

Prefer the existing stack and naming conventions. Do not introduce a new
observability dependency or vendor-specific system unless the project already
uses it or the user explicitly requests it. Identify generated, user-controlled,
or sensitive values before they enter telemetry. Check APIs and semantic
conventions against the project's installed versions before copying examples.

### 3. Write the telemetry contract

Define each proposed signal before implementing it. Record:

- stable name and signal type
- exact emission or measurement point
- value, unit, severity, status, and success or failure semantics
- attributes or labels, permitted sources, and size or cardinality limits
- correlation or propagation behavior
- counting, aggregation, sampling, and missing-data behavior
- expected query, dashboard, alert, investigation, or decision
- owner and operational documentation when applicable

For retries and multi-stage work, specify whose observation the signal records
and when the measurement starts and ends. An enqueue acknowledgement establishes
acceptance. A caller timeout alone leaves the remote outcome unknown. Measure job
completion where the worker or workflow records the terminal result, counting
attempts separately. Check dependent queries and alerts before changing a
signal's name, type, unit, or labels.

For each changed signal, record whether existing consumers still interpret it
correctly. Renamed labels, changed histogram boundaries, and new outcomes can
break queries even when export succeeds. If consumers must migrate, name the
owner, transition period, and removal check; avoid counting old and new signals
in the same aggregate during the transition.

Keep the contract proportional to the change. A short task note may suffice.
Use [Telemetry design and validation](references/telemetry-design-checklist.md)
for a contract template and the relevant signal-specific checks.

### 4. Instrument meaningful boundaries

Prefer boundaries where a maintainer can localize behavior or take action:

- incoming request, command, or workflow completion
- external service, database, filesystem, or network calls
- queue enqueue, dequeue, processing, and completion
- retry, timeout, circuit-breaker, and fallback boundaries
- long-running or resource-intensive processing stages
- process, worker, scheduler, or batch-job lifecycle events

Cover every relevant exit path without changing the workflow's control flow or
error semantics. Choose start- or completion-based counting deliberately and use
it consistently. Propagate context across approved boundaries using the project's
parentage and causal-link conventions; asynchronous execution alone does not
require a new trace or link.

Avoid low-value helper spans, per-iteration logs, or instrumentation already
provided by automatic libraries. Check for duplicate counting and duplicate error
reporting before adding manual signals.

### 5. Implement the smallest useful signal set

Choose the signal types needed to answer the question.

- **Logs:** Use stable event names, structured fields, intentional severity, and
  safe correlation context. Log decisions, state transitions, and actionable
  failures. Record an exception at the boundary that owns handling or reporting
  it instead of repeating it at every layer.
- **Metrics:** Measure quantities that can be aggregated and acted on. Define one
  quantity and unit per metric, keep label values bounded, and use distributions
  for latency or size when tails or objective thresholds matter. Do not rely on
  averages alone for skewed behavior.
- **Traces:** Create spans for meaningful units of work and remote or asynchronous
  boundaries. Preserve parentage or causal links, record relevant status and
  events, and keep attributes purposeful. Do not use sampled traces as the sole
  source for exact totals or error-rate denominators.
- **Profiles:** Capture representative, time-bounded CPU, memory, allocation, or
  contention evidence. Avoid permanent request-level profiling unless the
  platform and project explicitly support it safely.

Use shared identifiers only when they are safe and useful. Keep high-cardinality
identifiers out of metric labels; put diagnostic context in access-controlled
logs or traces only when project policy permits it.

### 6. Protect data and production behavior

Collect only data needed for the stated purpose. Exclude secrets, credentials,
session values, raw authorization data, unnecessary request or response bodies,
and personal or regulated data. Treat free-form error messages, URLs, headers,
query values, file paths, and payload fields as potentially sensitive and
high-cardinality. Hashing a predictable identifier does not necessarily make it
anonymous.

Review telemetry emitted by automatic instrumentation and third-party libraries,
not only fields added directly by the change. Apply redaction or allowlisting as
early as practical and verify the exported result after processors or collectors.

Telemetry must not silently become a new availability dependency. Use established
bounded buffering, timeout, retry, sampling, and drop behavior. Exporter or
collector failure should normally degrade visibility rather than fail the user
workflow unless an explicit requirement says otherwise. Assess expected event
volume, series cardinality, storage, retention, and runtime overhead. Check
existing pipeline health signals so dropped or delayed telemetry is visible.

### 7. Connect signals to operations

Make new signals usable:

- dashboards state scope, units, time window, expected range, and relevant release
  or environment context
- alerts identify user-visible symptoms or imminent operational risk, have an
  owner and response, and define threshold, duration, urgency, and recovery
- subcritical conditions go to dashboards or ticketed follow-up rather than
  repeatedly interrupting responders
- runbooks explain likely causes, diagnostic queries, mitigation, escalation, and
  known blind spots

Document sampling, aggregation, retention, and missing-data limitations in the
project's existing operational documentation. Use `update-project-docs` when
available for durable project-facing changes.

### 8. Validate end to end

Use isolated workloads for test traffic. Route alert tests to a test destination.
Production failure injection or notifying responders requires explicit
authorization. Establish the expected result from the scenario or the workflow's
recorded outcome before inspecting telemetry. For a dashboard, alert, or saved
query, run the actual expression with its filters, grouping, and time window.
Allow for the configured delivery delay and compare the result with the
expectation at the resolution the signal supports.

Select the checks that apply to the deliverable.

- Exercise relevant success, failure, timeout, retry, cancellation, and partial
  completion paths. Check the emission point, count, value, unit, severity,
  status, timestamp, and correlation against the contract.
- Query metrics through the intended consumer. Check how it represents zero
  traffic and missing data. For traces, check propagation and sampling across
  the relevant boundaries.
- Under representative load, check volume, metric cardinality, field sizes, and
  overhead. Exercise pipeline degradation where relevant and verify the
  workflow's result and latency.
- Check the changed dashboard view or alert. For alerts, exercise firing,
  deduplication, and recovery in the test environment.

Use focused automated checks for signal construction and counting where useful.
Use synthetic inputs when testing redaction. Verify both delivery of a permitted
event and the policy's effect on sensitive fields or events. Remove temporary
probes or record their owner and removal point.

## Handoff

Give the operator the question, signal or profile, query or capture procedure,
and action the result supports. State what was reused or changed, including any
consumer migration, data limits, or blind spots. For each relevant check record
the environment, scenario, expected and observed result, and whether it passed,
failed, or was not run. Share sanitized counts or excerpts. Keep sensitive raw
captures in their approved location.

For implementation, report **implemented and verified** within the stated scope
or **implemented, verification incomplete** with the remaining checks and access
needed. For an existing signal or one-time profile, report what you observed and
where. Label design- or review-only work and blocked work explicitly. Reserve
performance or reliability improvement claims for comparable before-and-after
measurements, including their limits.
