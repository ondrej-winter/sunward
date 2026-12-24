---
name: deprecation-and-migration
description: Plan and execute safe deprecations, migrations, replacements, and removals by measuring usage, supporting consumers, preserving compatibility, and making evidence-based removal decisions.
metadata:
  version: "2.1.0"
  last-verified: "2026-12-24T13:08:42Z"
---

# Deprecation and Migration

Use this skill when replacing, retiring, consolidating, or removing a system,
interface, feature, dependency, workflow, configuration surface, or documented
behavior. The goal is to reduce long-term maintenance cost without surprising
active consumers or breaking compatibility-sensitive paths.

Deprecation is the decision and communication process. Migration is the work of
moving consumers safely from the old path to the new one. Removal happens only
after usage evidence, observation limits, and residual risk have been evaluated.

Keep completion states distinct:

- A deprecation or migration plan may be complete when it records evidence gaps,
  owners, support windows, migration steps, removal gates, and verification
  methods. Label it planning-only and not executed.
- An executed migration requires changing each in-scope consumer and verifying
  compatibility.
- A removal requires the applicable evidence, approvals, cleanup, and
  post-removal validation.

Apply only the phases in scope. For a plan, describe the actions and draft the
notice. Check authorization separately before sending a notice, migrating a
consumer, or removing a surface. If execution lacks required access or approval,
report the affected phase as blocked.

## When to use this skill

Use this skill when:

- replacing an old implementation, API, library, adapter, workflow, or feature
- consolidating duplicate behavior
- removing dead or unowned code that may still have consumers
- migrating users, services, modules, data, configuration, or documentation
- deciding whether to maintain a legacy path or invest in removal
- designing a new interface and planning how it could be retired later

Do not use this skill to remove behavior just because it is inconvenient. First
verify ownership, usage, replacement readiness, and migration risk.

## Principles

- Code and operational surfaces carry maintenance cost. Remove what no longer
  earns its keep, but do it safely.
- Observable behavior becomes a contract when consumers depend on it, even if it
  was undocumented.
- Deprecation without a usable replacement is usually abandonment, not migration.
- Consumers need clear timelines, compatibility notes, tooling, and support.
- Removal is complete only when code, tests, docs, configuration, monitoring, and
  references are cleaned up.

## Steps

### 1. Decide whether deprecation is justified

Answer:

- What unique value does the old path still provide?
- Who or what consumes it?
- What observable behavior do consumers rely on?
- What replacement exists, and is it ready?
- What is the migration cost for each consumer group?
- What is the cost or risk of keeping the old path?
- What happens if migration is delayed?

If active consumers remain and no replacement exists, build or identify the
replacement before announcing removal.

### 2. Measure usage and ownership

Gather usage evidence from available metrics, logs, dependency analysis,
repository search, configuration, support tickets, runtime traces, docs, and
owner interviews.

Record:

- active consumers and owners
- removal owner and decision maker
- whether the consumer population is controlled or open-ended
- known undocumented dependencies
- usage volume and criticality
- measurement coverage, observation window, and telemetry blind spots
- compatibility-sensitive behaviors
- data, configuration, or integration points affected
- unknowns that require follow-up

### 3. Choose advisory or compulsory deprecation

Use advisory deprecation when migration is optional or the old path can remain
stable for a while. Use compulsory deprecation only when risk, cost, security,
compliance, or blocking complexity justifies a deadline.

For compulsory deprecation, provide:

- deadline and rationale
- working replacement
- migration guide
- support path
- verification method
- exception process when needed

### 4. Prepare the replacement and migration path

Before broad announcement, confirm the replacement:

- covers critical use cases
- has parity or intentionally documented differences and compatibility limits
- is validated in representative environments
- has rollback or fallback guidance when applicable
- exposes enough observability to compare old and new behavior and prove usage
  decline on the old path
- includes migration tooling or examples when migration is repetitive

Use incremental migration patterns when risk is high, such as parallel run,
adapter, compatibility shim, feature flag, canary, staged rollout, or staged
consumer migration.

For a mixed-version transition, define which old and new readers/writers may
coexist, who owns writes, and how partial migration is resumed. Shadow or parallel
runs must not duplicate external effects. Before promising rollback, verify that
the old consumer can still read data and configuration written by the replacement;
otherwise specify roll-forward or compensation and its limits.

Preserve authorization, tenant isolation, redaction and retention across both
paths, including backfills, temporary copies and rollback. A compatibility shim
must not bypass a newly required security check. Account for credential
revocation and deletion requests during the transition; do not restore revoked
access or deleted sensitive data when falling back. Test denial paths alongside
successful mixed-version use.

For backfills or parallel runs, define bounded batch size, concurrency, rate and
retry limits, durable progress checkpoints, and pause/resume behavior. Account
for the combined load of old, new, and migration work. Measure representative
throughput and impact on live latency or resource budgets before scaling up;
pause or throttle when the agreed limits are exceeded.

### 5. Announce and document

Write a concise notice:

```md
## Deprecation notice: <old_surface>

Status: <advisory or compulsory>
Replacement: <new_surface>
Reason: <why this is changing>
Removal owner: <owner or decision maker>
Migration deadline: <date or none>
Affected consumers: <known scope>
Removal criteria: <evidence, support window, approvals, and risk acceptance>
Evidence classification: <observed active usage, proven zero usage, no known active consumers, or remaining usage cannot be observed>
Observation coverage: <population, window and blind spots>
Migration steps:

1. <step>
2. <step>

Verification: <how to prove migration worked>
Support or escalation: <contact or process>
```

Keep the notice close to the old surface and in durable project documentation.

### 6. Migrate incrementally

For each consumer:

1. Identify old-path touchpoints.
2. Move to the replacement.
3. Verify behavior and compatibility.
4. Remove references to the old path.
5. Record completion or remaining risk.

If you own the deprecated surface, prefer helping or automating consumer migration
over leaving consumers to infer the work.

### 7. Make an evidence-based removal decision

Before removal, classify the strongest conclusion the available evidence supports.
Record observation coverage separately so gaps cannot hide a confirmed caller.

- **Observed active usage:** one or more consumers still use the old surface.
  Record the consumers or cohorts, evidence, owner and migration or exception
  status. This classification takes precedence whenever active use is observed.
- **Proven zero usage:** the consumer population is controlled, measurement is
  sufficiently complete, and a representative observation window shows no active
  usage.
- **No known active consumers:** available telemetry, dependency checks, repository
  searches, records, and owner outreach found no active consumer, but coverage is
  incomplete.
- **Remaining usage cannot be observed:** the relevant consumer population is
  outside available observation, such as offline clients or externally owned
  installations. Record what prevents observation.

Do not claim proven zero usage when the consumer population or measurement coverage
is incomplete. Record the evidence sources, observation window, blind spots, and
classification in the removal decision.

For every classification, verify:

- fallback or rollback expectations are clear
- replacement behavior is stable under representative usage
- tests cover the replacement independently, with compatibility tests retained
  for the old path while its support obligations remain in force
- stakeholders accept the removal timing

Require proven zero usage when consumers are controlled and measurement is
sufficiently complete. Confirmed active use in that population holds removal
until migration and a new observation window establish zero use. For other
populations, keep the old path available while confirmed consumers migrate.
A decision to end support with a known active consumer must identify the
impact, that consumer's disposition, and the decision maker's explicit
exception. Removal of an incompletely observable surface also requires:

- the documented support window and migration deadline have elapsed
- affected audiences received reasonable migration notice through available
  channels
- the replacement and migration guidance are ready
- the removal owner approves the decision
- unresolved exceptions are closed or explicitly accepted
- residual risk, including potentially unobserved usage, is documented and
  explicitly accepted by the decision maker

### 8. Remove and verify

After the removal decision, remove obsolete code, configuration, flags and
shims within scope. Update affected alerts, dashboards, docs and examples.
Regenerate derived files through the project workflow. Retain any migration or
historical notice that consumers still need.

Retire only assertions specific to the withdrawn behavior. Preserve coverage
of shared guarantees and supported historical data. Exercise the replacement
through an affected consumer with the old path absent. Check the agreed response
to a legacy request where applicable and look for calls that still depend on
the removed path. Record the revision, environment and result. If removal
already happened but a required check failed or could not run, report that
state and the recovery or verification step still needed.

## Red flags

- removal announced without usage evidence or documented observation limits
- no working replacement or migration guide
- active consumers with no owner or support path
- deprecated path keeps receiving new features
- advisory deprecation remains unresolved indefinitely
- compatibility behavior changed without notice
- evidence labeled as proven zero usage despite uncontrolled consumers or
  incomplete measurement
- incompletely observable path removed without an elapsed support window, owner
  approval, and explicit residual-risk acceptance
- documentation and configuration still reference removed behavior

## Output checklist

- distinguish planned, executed and verified phases, including any failed,
  blocked or unverified steps
- deprecation rationale and scope are explicit
- active usage, ownership, measurement coverage, and blind spots were assessed
- removal owner and decision maker are known
- replacement readiness is verified
- advisory or compulsory status is documented
- migration guide and support path exist
- consumers are migrated incrementally where needed
- removal evidence records observed active usage, proven zero usage, no known
  active consumers, or remaining usage that cannot be observed, alongside coverage
- known active consumers have migration work or an explicitly recorded
  disposition before an approved end of support
- proven zero usage is required where consumers and measurement are controlled;
  otherwise the support window, notice, approval, and residual-risk gates are met
- obsolete code and references are cleaned up and post-removal checks are recorded
- planning-only results identify required execution and evidence without claiming
  that consumers migrated or the old surface was removed
