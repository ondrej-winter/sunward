---
name: performance-optimization
description: Optimizes software performance using measurement-driven diagnosis, targeted fixes, and regression guards. Use when performance requirements exist, users or monitoring report slow behavior, a regression is suspected, or profiling reveals bottlenecks that need fixing.
metadata:
  version: "1.7.0"
  last-verified: "2026-12-24T13:08:58Z"
---

# Performance Optimization

## Overview

Measure before optimizing. Without measurement, guesswork leads to premature
optimization that adds complexity without improving what matters. Establish a
baseline, identify the actual bottleneck, apply the smallest targeted fix, measure
again, and add a guard so the issue does not return.

Use concrete technology guidance only after identifying the system type and the
metric that matters. A web page, batch job, API, database query, command-line
tool, and embedded service can all be "slow" for different reasons.

## Execution boundary

For an investigation or review, stop at the measured findings, remaining
uncertainty and recommended next check or change. Apply fixes and add guards
only within the requested scope.

A completed optimization requires a representative baseline, evidence identifying
the bottleneck, a targeted change, a comparable after-measurement, and relevant
correctness checks. If the required runtime, workload, profiler, benchmark, or
telemetry is unavailable, return a measurement or optimization proposal only when
it is independently useful. Label it design-only and runtime-unverified, and do
not implement or claim an improvement from inspection alone. If the request
requires a verified performance fix, report the workflow as blocked.

## When to use this skill

Use this skill when:

- performance requirements exist in a specification, service objective, contract,
  or acceptance criterion
- users, operators, tests, or monitoring report slow behavior
- a change may have introduced a performance regression
- a feature handles larger data volumes, higher concurrency, bigger payloads, or
  more expensive work than existing paths
- profiling, tracing, logs, or resource metrics identify a bottleneck that needs a
  fix

Do not use this skill when:

- there is no evidence of a performance problem and no explicit performance goal
- the proposed change is a speculative micro-optimization
- the optimization would make correctness, security, or maintainability worse
  without a documented trade-off

For suspected ongoing production impact, prioritize mitigation through
`production-incident-response` when available or the service's incident
procedure. Pass along affected operations, cohorts and timing evidence.
Use `debugging-and-error-recovery` for failures still needing reproduction,
`add-observability` for missing signals, and `shipping-and-launch` for release
decisions when those skills are available.

## Steps

```text
1. MEASURE: Capture a baseline with realistic conditions.
2. IDENTIFY: Find the actual bottleneck, not an assumed one.
3. FIX: Address the specific bottleneck with the smallest useful change.
4. VERIFY: Re-measure the same scenario and compare with the baseline.
5. GUARD: Add monitoring, tests, budgets, or review checks to prevent regression.
```

### Step 1: Measure

Start with the user-visible symptom and the metric that would prove improvement.
Useful metric categories include:

- latency: response time, startup time, render time, queue wait time, or end-to-end
  task duration
- throughput: requests, jobs, messages, records, or operations per time unit
- resource use: CPU, memory, I/O, network transfer, storage, power, or cost
- scalability: behavior as data volume, concurrency, payload size, or dependency
  latency grows
- reliability under load: timeouts, retries, error rate, saturation, or backpressure

Use complementary measurement sources when possible:

- production telemetry or real-user data to validate impact in real conditions
- synthetic benchmarks or repeatable tests to isolate causes
- profiles, traces, logs, query plans, and resource metrics to locate bottlenecks
- representative fixtures, datasets, network conditions, and concurrency levels

Use synthetic or minimized data and protect profiles, traces and heap captures
from exposing secrets or personal data. Run load tests against an isolated or
explicitly authorized target, with bounded load and stopping thresholds; a
measurement request does not authorize disrupting production or third parties.

For noisy metrics, run enough repetitions to distinguish the change from normal
variation. Report a suitable summary such as a percentile, range, confidence
interval, or other distribution measure, and include the sample count instead of
relying on one unusually fast or slow run.

For load tests, record offered request rate, achieved throughput, concurrency,
duration, completed/failed/timed-out counts, and the latency boundary, including
queue wait when relevant. A generator that waits for each response can reduce
offered load as the system slows; verify that its arrival model matches the
workload and that the generator itself is not saturated. Do not report only the
latency of successful requests while omitting overload failures.

Record the baseline in a format that can be compared after the fix:

```text
PERFORMANCE BASELINE
Scenario: <operation_or_user_flow>
Metric: <metric_name>
Current: <value_and_unit>
Target: <value_and_unit>
Conditions: <data_volume, concurrency, environment, network, or workload notes>
Evidence: <profile, trace, log, test run, dashboard, or benchmark reference>
```

### Where to start measuring

Use the symptom to decide what to measure first:

```text
What is slow?

- Startup or initial load
  - Large artifacts, expensive initialization, dependency loading, or cold caches?
  - Slow external dependencies, configuration reads, or migrations?
- Interactive or request-response path
  - Blocking work on the critical path?
  - Repeated computation, repeated I/O, or avoidable serialization?
  - Dependency latency, network waterfalls, or contention?
- Data access
  - Missing indexes, full scans, N+1 access patterns, oversized payloads, or
    unbounded reads?
- Batch or background work
  - Inefficient loops, lack of batching, excessive retries, or poor parallelism?
- Resource saturation
  - CPU-bound work, memory growth, garbage collection pressure, I/O wait, lock
    contention, or connection pool exhaustion?
```

### Step 2: Identify the bottleneck

Common bottleneck categories:

| Symptom                       | Likely cause                                                                     | Investigation                                 |
| ----------------------------- | -------------------------------------------------------------------------------- | --------------------------------------------- |
| High latency on one operation | Hot-path computation, dependency call, or storage access                         | Trace the operation and profile the slow span |
| Latency grows with data size  | Unbounded reads, inefficient algorithm, missing index, or large payload          | Test with representative data volumes         |
| High resource use             | Repeated work, memory retention, large allocations, or inefficient serialization | Inspect profiles and resource metrics         |
| Intermittent slowness         | Contention, retries, saturation, cold starts, or external dependency variance    | Compare traces across fast and slow cases     |
| Poor perceived responsiveness | Blocking user-visible work or delaying first useful output                       | Measure the user-visible milestone directly   |

### Step 3: Fix the identified bottleneck

Prefer removing unnecessary work before adding caches or complex infrastructure.
Common targets include repeated dependent reads, unbounded processing, repeated
expensive computation, unbounded caches or queues, and oversized artifacts or
payloads. Apply only the pattern supported by the measurements. For detailed
technology-neutral examples, see [optimization patterns](references/optimization-patterns.md).

### Step 4: Verify the fix

Re-run the same scenario under comparable conditions. Do not claim improvement
from a different workload, smaller dataset, warmer cache, or more powerful
environment unless that difference is intentional and documented.

Repeat measurements when results vary, compare the same summary statistic, and
report the sample count and spread needed to support the conclusion. Account for
warm-up, cache state, background load, and rate limiting when they affect the
scenario.

```text
PERFORMANCE RESULT
Scenario: <operation_or_user_flow>
Before: <value_and_unit>
After: <value_and_unit>
Target: <value_and_unit>
Change: <summary_of_fix>
Trade-offs: <complexity, cost, resource, correctness, or maintainability notes>
Evidence: <profile, trace, log, test run, dashboard, or benchmark reference>
```

If the metric did not improve enough, keep the measurement and repeat the
workflow. Discard or revise the attempted optimization when it adds cost without
a demonstrated benefit. Retain it only for a separately justified requirement,
without claiming a performance win. Failed optimizations are useful evidence
when they rule out a suspected cause.

### Step 5: Guard against regression

Choose guards that fit the project and risk:

- performance budgets for latency, throughput, artifact size, memory, payload size,
  or resource cost
- regression tests or benchmarks for critical paths
- production monitors and alerts for user-visible metrics
- review checklist items for hot paths, data access, payloads, and caching
- documentation of expected data volume, concurrency, and trade-offs

Use placeholders for project-specific commands:

```sh
<benchmark_command>
<load_test_command>
<profile_command>
<quality_gate_command>
```

## Domain-specific guidance

Load domain guidance only when it matches the measured system. For browser-facing
work, see [web performance](references/web-performance.md) for web metrics and investigation
examples.

## Performance budgets

Set budgets for the metrics that matter to the system. Examples:

```text
API or service latency: <p95_latency_budget>
Batch job duration: <duration_budget>
Startup time: <startup_budget>
Memory use: <memory_budget>
Artifact or payload size: <size_budget>
Throughput: <throughput_budget>
User-visible milestone: <user_visible_budget>
```

Budgets should be enforced by the project's normal test, monitoring, review, or
release process. Avoid assuming a particular CI provider, package manager, or
benchmarking tool.

## See also

- For a concise planning and verification checklist, see
  [performance checklist](references/performance-checklist.md).
- For common bottleneck-removal patterns, see
  [optimization patterns](references/optimization-patterns.md).
- For browser-specific metrics and investigation prompts, see
  [web performance](references/web-performance.md).

## Common rationalizations

| Rationalization                                  | Reality                                                                                                              |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| "We will optimize later."                        | Performance debt compounds when hot paths and data models harden around slow assumptions.                            |
| "It is fast on my machine."                      | Local conditions rarely match real users, production data, or operational load.                                      |
| "This optimization is obvious."                  | If you did not measure, you do not know whether it improves the target metric.                                       |
| "Users will not notice this delay."              | Users notice delays in the context of their task; measure the user-visible milestone.                                |
| "The framework or platform handles performance." | Tools help, but they cannot remove unbounded work, inefficient access patterns, or oversized payloads by themselves. |

## Red flags

- optimization without profiling data, baseline metrics, or explicit performance
  requirements
- changes that improve one metric while silently harming correctness, security, or
  maintainability
- unbounded reads, writes, queues, caches, retries, or payloads
- repeated dependency calls or storage access inside loops
- benchmarks that use unrealistic data, concurrency, environment, or cache state
- performance budgets that exist but are not checked by tests, monitoring, review,
  or release gates

## Verification

After any performance-related change:

- [ ] Before and after measurements exist with specific numbers and units.
- [ ] Noisy measurements include enough repetitions and report variability.
- [ ] The measured scenario matches the user-visible symptom or requirement.
- [ ] The specific bottleneck was identified and addressed.
- [ ] The result was compared against the baseline and target.
- [ ] Trade-offs and remaining risks were documented.
- [ ] Regression guards were added or the reason for skipping them was recorded.
- [ ] Existing correctness checks still pass.
- [ ] Any proposal produced without runtime measurement is labeled design-only and
      runtime-unverified and makes no performance-improvement claim.
