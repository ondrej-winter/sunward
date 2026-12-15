# Telemetry Design and Validation Checklist

Use the relevant sections when designing a signal, capturing a profile, or
checking how an operator consumes telemetry.

## Telemetry contract

Write one contract per signal or tightly related signal family.

| Concern | Decision |
| --- | --- |
| Operational question | `<question_the_signal_answers>` |
| Consumer and response | `<owner_or_consumer>`; `<decision_or_action>` |
| Workflow and boundary | `<workflow>`, `<observer>`, `<emission_or_measurement_point>` |
| Signal | `<log_event_metric_span_or_profile>` |
| Name and meaning | `<stable_name>`; `<plain_language_semantics>` |
| Outcome semantics | `<success_failure_timeout_cancel_retry_rules>` |
| Value and unit | `<value>`; `<base_or_project_standard_unit>` |
| Attributes or labels | `<field>`: `<allowed_source_size_limit_and_metric_cardinality_bound>` |
| Correlation | `<request_trace_job_or_safe_domain_identifier>` |
| Aggregation or sampling | `<temporality_distribution_sampling_or_rollup>` |
| Missing-data behavior | `<zero_absent_delayed_dropped_or_unknown>` |
| Operational surface | `<query_dashboard_alert_runbook_or_analysis>` |
| Data handling | `<classification_redaction_retention_and_access>` |
| Expected volume | `<events_or_series_and_growth_assumptions>` |
| Validation evidence | `<environment_and_scenario>`, `<query_or_capture>`, `<expected_and_observed_result_or_remaining_check>` |

Reject or redesign a proposed signal when its meaning changes by call site, its
cost or data exposure cannot be controlled, or nobody can explain how it will be
used. Bound metric label cardinality; bound log and span field sizes and apply
data policy without excluding useful, permitted diagnostic identifiers.

### Worked check for job success

The on-call dashboard measures the fraction of terminal jobs that succeeded.
In an isolated run, job A fails its first attempt and succeeds on retry. Job B
fails its only attempt and reaches terminal failure. Use the worker's recorded
terminal states to establish the expected dashboard result.

| Population in the test window | Successes | Total | Success fraction |
| --- | ---: | ---: | ---: |
| Terminal jobs | 1 | 2 | 1/2 |
| Completed attempts | 1 | 3 | 1/3 |

Run the dashboard expression for that workload and window after ingestion. A
result of 1/3 points to attempt counting. Inspect the expression and emission
boundary before adding another metric. If only enqueue acknowledgements are
available, report the gap in terminal outcomes. For durations, state whether
job time includes queueing and backoff. Measure attempt time within each attempt.

## Logs

- Use a stable event name or message template; keep dynamic values in structured
  fields.
- Use the project's severity levels consistently. Severity should reflect the
  event's operational significance, not merely that an exception object exists.
- Include the event timestamp through the established logging API. Preserve an
  observed or ingestion timestamp separately when the stack supports it.
- Add trace, span, request, or job correlation through the project's standard
  context mechanism rather than passing ad hoc fields through every function.
- Record exception details where the error is handled, transformed, or reported.
  Avoid duplicate stack traces at every propagation layer.
- Prefer bounded categories such as error class, operation, dependency, or
  outcome over raw error text for filtering and aggregation.
- Do not log secrets, authentication data, full payloads, or unreviewed headers,
  URLs, query values, filenames, or user content.
- Estimate log volume on normal and failure paths. Avoid per-record or per-loop
  informational logs on high-throughput paths unless sampling or rate limiting is
  established.

## Metrics

- Give each metric one stable quantity and unit. Follow the project's naming and
  base-unit conventions.
- Choose the measurement type deliberately:
  - monotonic counter for events or accumulated amounts
  - gauge for state that can rise and fall
  - distribution or histogram for latency, size, age, and other value ranges
- Define the counting point. Completion-based counts often align with duration
  and outcome metrics, but the project's existing convention takes precedence.
- For ratios, ensure numerator and denominator cover the same population and time
  semantics. Aggregate their counts or rates before division; do not average
  per-instance percentages. Define zero-denominator behavior.
- For latency or size objectives, choose a distribution whose resolution or
  buckets distinguish acceptable from unacceptable outcomes. An average alone
  hides tail behavior.
- Initialize known bounded series when the stack supports it and zero versus
  absence changes query or alert behavior.
- Use labels only for dimensions with bounded, operationally useful value sets.
  Never use user IDs, email addresses, request IDs, timestamps, raw URLs, free-form
  errors, or other unbounded values as labels.
- Estimate worst-case active series from the combinations of label values,
  resources, deployment scale, and the representation's bucket or quantile
  series. Start with fewer dimensions and add one only for a concrete query.
- Check cumulative versus delta temporality and restart behavior. For Prometheus
  counter rates, apply [rate before aggregation](https://prometheus.io/docs/prometheus/latest/querying/functions/#rate)
  so resets remain detectable.
- Confirm aggregation across processes or instances. Merge compatible histogram
  distributions before calculating a fleet percentile; do not average
  per-instance percentiles. See [histograms and summaries](https://prometheus.io/docs/practices/histograms/).

## Traces

- Create spans around meaningful operations, remote calls, and asynchronous
  producer or consumer work, not every helper function.
- Extract and inject context with the established propagator and the project's
  trust-boundary policy. Validate untrusted incoming context and restrict outgoing
  context and baggage to approved fields and destinations. Trace IDs and baggage
  are not proof of identity or authorization. See
  [propagation security](https://opentelemetry.io/docs/concepts/context-propagation/#security-best-practices).
- Follow the stack's parent/link conventions. Use links for multiple causal
  predecessors, batches, or work without one suitable parent. A child can outlive
  its parent; asynchronous execution alone does not require a link. For
  OpenTelemetry, check [span lifetime rules](https://opentelemetry.io/docs/specs/otel/trace/api/#end)
  and [messaging conventions](https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/#consumer-spans).
- Use the project's span kinds, names, status rules, semantic attributes, and
  error-recording conventions. Keep span names stable; put permitted diagnostic
  identifiers in attributes.
- Put stable query dimensions in attributes. Put time-ordered facts that belong to
  the operation in span events when supported.
- Avoid full payloads, unrestricted SQL or query text, credentials, personal data,
  and attributes without size or count limits.
- Document head, tail, probability, or rule-based sampling and its blind spots.
  Ensure errors and slow operations receive the intended treatment where the
  stack supports it.
- Use unsampled metrics for operational traffic and outcome rates, and document
  collection gaps. Unsampled telemetry is not automatically lossless accounting;
  exact totals require a source with the necessary delivery and durability
  guarantees.
- Check span volume, attribute size, fan-out, and exporter behavior under load.

## Profiles

- State the resource question: CPU time, allocations, retained memory, locks,
  contention, I/O wait, or another supported dimension.
- Capture a representative workload, duration, concurrency, data shape, runtime,
  and environment.
- Record warm-up, cache, sampling frequency, and build-mode assumptions.
- Protect profile artifacts because stack frames, paths, labels, and heap data may
  reveal sensitive implementation or user information.
- Compare like with like. A profile can localize cost but does not by itself prove
  a user-visible performance improvement.
- Remove temporary probes, document their owner and removal point, or justify
  keeping them as permanent signals before handoff.

## Dashboards

- Lead with user-visible health: traffic or work volume, success or error rate,
  latency or freshness, and saturation where relevant.
- Add dependency and internal-cause panels that help explain those symptoms.
- Label units, aggregation, percentile, environment, region, service, and time
  window clearly.
- Mark deploys, configuration changes, or experiments when the platform supports
  annotations.
- Link to the owning service, alert, runbook, or trace and log views when useful.
- Test empty, partial, delayed, and high-volume states. A blank panel must not be
  indistinguishable from healthy zero traffic.

## Alerts

- Page for user-visible symptoms or imminent material risk, not every internal
  anomaly. Use lower-urgency follow-up for conditions that do not need immediate
  human action.
- Define owner, urgency, threshold or objective, evaluation window, minimum
  duration, recovery condition, and routing.
- Include enough context to identify scope and start diagnosis without embedding
  sensitive data.
- Link to a current runbook with verification, mitigation, escalation, and
  rollback or disablement steps.
- Account for low traffic, missing data, delayed ingestion, maintenance, and
  deployment transitions.
- Test that the alert fires for the intended condition, avoids duplicate pages for
  one incident, and resolves when service health recovers.
- Review alert volume after rollout. Repeated non-actionable alerts are defects,
  not background noise to accept indefinitely.

## End-to-end validation matrix

| Scenario | Evidence to capture |
| --- | --- |
| Success | Expected event, count, duration, status, and correlation |
| Expected rejection | Correct outcome category without false error severity |
| Failure | One owned error record and correct failure count or span status |
| Timeout or cancellation | Distinct semantics where operators need them |
| Retry or redelivery | Attempt and terminal counts agree with the known workload |
| Partial completion | Completed and incomplete work can be distinguished |
| Concurrent work | Context does not leak across requests, jobs, or tenants |
| Untrusted context | Malformed input is handled safely; outgoing context respects boundary policy |
| Export unavailable | Workflow remains correct; buffering, drop, and recovery are bounded |
| Short-lived process with buffered export | Normal exit completes within the shutdown budget and the consumer sees the final record within the delivery window |
| Sensitive input | A permitted control event arrives. The synthetic sensitive field or event is redacted or dropped as specified |
| High-cardinality input | Labels remain bounded and volume stays within expectations |
| Representative load | Runtime overhead, event volume, and active series are acceptable |
| Aggregation or restart | Counts, rates, distributions, and missing-data behavior remain meaningful |
| Dashboard or alert | Consumer query agrees with the expected result for its population and window. The alert fires, deduplicates, and recovers as designed |

Select relevant rows rather than treating every row as mandatory. Use local
captures or automated tests for signal construction and counting semantics, then
exercise the configured path before claiming end-to-end verification. Use test
alert destinations and isolated workloads. Live responder notifications or
production failure injection need explicit authorization. For short-lived
processes, check the exporter's shutdown budget and state any known delivery
limits on forced termination. OpenTelemetry defines the tracing provider's shutdown
contract in the [Tracing SDK specification](https://opentelemetry.io/docs/specs/otel/trace/sdk/#shutdown).
