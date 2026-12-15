---
name: api-and-interface-design
description: Design or review stable APIs and interfaces that are explicit, compatible, and hard to misuse. Use when creating or changing HTTP, event, library, module, CLI, component, schema, configuration, plugin, or other durable integration contracts.
metadata:
  version: "1.5.0"
  last-verified: "2026-12-07T20:30:21Z"
---

# API and Interface Design

Use this skill for a boundary another caller relies on. Trace a consumer task
through its normal entry point, including what the caller does when it fails.
A private helper refactor belongs here only if it changes a durable contract.

Match the work to the request.

- **Review or audit.** Inspect the existing contract or proposed diff. Report
  each material finding with its location, caller-visible consequence, evidence,
  and a correction or check. If the evidence supports no finding, identify what
  you reviewed. Keep a review-only task read-only.
- **Design.** Propose the contract in the project's usual format. Mark open
  decisions and give concrete examples and checks for the intended consumers.
- **Implement or improve.** If the provider violates an existing promise, repair
  the behavior at its source. If the contract changes, update its authoritative
  definition and provider, adapt affected in-scope callers, and regenerate
  affected artifacts through the project's workflow. Exercise the result through
  a consumer entry point.

## Design rules

- Treat observable behavior as a compatibility surface, including defaults,
  errors, ordering, side effects, and documented timing or limits.
- Follow the boundary's established domain language and local conventions before
  introducing a new style.
- Prefer one evolvable contract over indefinitely maintained parallel versions.
- Make correct use obvious and incorrect use difficult or invalid.
- Validate untrusted data once at the boundary, then use trusted internal forms.
- Do not claim compatibility without evidence about affected consumers.

## Steps

For an audit, use the steps as questions about the existing contract. For a
narrow change, follow the affected behavior and the callers that depend on it.

### 1. Inspect the existing boundary before designing

Identify the authoritative artifact and its generated or synchronized copies.
For an existing interface, compare the behavior under review with what supported
callers received in the released schema, types, help, or documentation. Trace
actual usage in call sites, scripts, fixtures, or runtime evidence. Record any
external consumers you cannot inspect and the guarantees they were given.

Separate what you find into:

- **Observed:** current behavior supported by code, tests, traffic, or consumer use.
- **Required:** behavior mandated by the request, accepted decisions, or an
  existing contract.
- **Proposed:** a design choice not yet established.
- **Unknown:** a fact or consumer expectation that still needs evidence.

For each material observation, identify the code inspected, fixture executed,
or deployed behavior observed. If a gap changes compatibility, security,
correctness, or consumer work, name the evidence needed to resolve it.

### 2. Write a boundary brief

Record enough context to constrain the design:

```md
Boundary: <name and kind>
Purpose: <one responsibility>
Consumers: <types, owners, and known versions or capabilities>
Stability: <private, internal cross-team, partner, or public>
Trust boundary: <trusted and untrusted sides>
Current source of truth: <schema, type, help text, docs, tests, or implementation>
Constraints: <latency, scale, availability, ordering, retries, rate limits, or none>
```

Use the brief to capture decisions missing from the existing artifacts. Keep
unrelated consumer tasks in separate operations where they have distinct
responsibilities.

### 3. Define the smallest complete contract

Use the project's established contract format, such as a type definition,
OpenAPI document, schema, protocol definition, command help text, component API,
ADR, README section, or executable fixture.

For each interaction, specify the behavior a caller needs to rely on. Use the
relevant items below.

- intent and preconditions
- required, optional, nullable, and mutually exclusive inputs
- output shape, generated fields, and ownership of values
- invariants, defaults, units, formats, and identifier semantics
- side effects, atomicity, concurrency, and ordering guarantees
- failure, timeout, cancellation, and retry behavior
- authorization or capability requirements when observable to the caller
- common, edge, and failure examples

A compact neutral record is often enough:

```md
Operation: <intent-oriented name>
Input: <fields, constraints, omission/null semantics>
Output: <result and system-owned fields>
Effects: <state changes, atomicity, ordering>
Failures: <stable code, condition, retryability, recovery>
Compatibility: <what consumers may ignore or must handle>
Examples: <success and representative failure>
```

Separate creation input, update input, returned output, and internal representation
when their ownership or constraints differ. Prevent callers from assigning or
overwriting provider-owned identifiers, timestamps, audit fields, or computed
values. Document any existing resource identifiers or opaque version tokens that
callers return for targeting or concurrency checks.

### 4. Make the contract predictable and hard to misuse

Use domain names rather than storage, framework, transport, or vendor terms.
Apply one convention for casing, tense, units, identifiers, booleans, operations,
and status values within the boundary.

Prefer designs that encode valid choices directly:

- use constrained domain values instead of loosely related flags
- distinguish absent, empty, null, zero, and default when their meanings differ
- avoid parameters whose meaning changes based on another hidden condition
- use safe defaults and require explicit opt-in for destructive behavior
- avoid exposing persistence models, SDK objects, framework responses, or mutable
  internals as public contract types
- define how consumers handle unknown fields, values, operations, or event types

Do not make consumers reconstruct domain meaning from message text or several
weakly related fields.

Validation establishes input shape, not permission. For protected operations,
define authorization for the actor, action, resource and tenant at execution
time, including individual items in batches. Scope caches, cursors and
idempotency records so replay or reuse cannot reveal another actor's data or
bypass a changed permission. Include denied and cross-tenant consumer tests.

### 5. Define failures, retries, and side effects together

Choose one error strategy per boundary and apply it consistently. It may use
status plus a structured body, typed errors or result values, exit codes plus
output, rejected events, or another locally established mechanism.

For every caller-actionable failure, define:

- a stable machine-readable identifier
- the condition that produces it
- safe human-readable context
- whether retry is allowed and under what conditions
- whether work may already have completed or partially completed
- the caller's recovery action

Human-readable messages may change and should not be the only machine contract.
Do not expose secrets or provider internals, such as stack traces, internal
queries, or sensitive paths. Safe caller-visible filenames or paths may be
included when needed to explain an error and support recovery.

If callers can retry a state-changing operation, define idempotency, deduplication,
or conflict behavior. A timeout or lost response does not prove that the provider
made no change.

Distinguish cancelling the caller's wait from cancelling provider work. State
whether cancellation is advisory, how callers learn the final outcome, and how
they reconcile an unknown outcome before retrying. Do not promise rollback merely
because a deadline expired or a cancellation request was accepted.

### 6. Specify collections, updates, and concurrency

For list or search operations, define limits, empty results, ordering, and
supported filters. For paginated results, specify page-token rules and what
happens when data changes between pages. For a stream, explain how callers
observe completion or failure after partial delivery and how they resume if
the contract supports it.

For a batch, distinguish rejection of the whole request from individual item
outcomes. State whether the operation is atomic and how callers match results
to inputs. If some items can commit before a failure, specify how to identify
completed, failed, and uncertain items. Explain which items can be retried
safely and how callers reconcile a lost response.

For updates, define:

- replacement versus partial-update semantics
- omitted versus explicit empty or null values
- which fields are caller-owned or system-owned
- idempotency and validation behavior
- conflict detection, version tokens, or last-write behavior
- atomicity across multiple changed fields or items

Do not promise a stable order, snapshot, or exactly-once effect unless the
implementation and verification can support it.

### 7. Assess compatibility from each consumer's perspective

Compare the promises made to supported consumers and the behavior they rely
on. For a first contract with no predecessor, record that fact and check the
proposed behavior against intended use. For a change, classify each affected
surface and consumer. Use a table when their outcomes differ.

```md
| Surface | Current | Proposed | Affected consumers | Classification | Evidence or mitigation |
| --- | --- | --- | --- | --- | --- |
| <surface> | <behavior> | <behavior> | <who> | <classification> | <proof or action> |
```

Use these classifications:

- **Compatible:** the change preserves the guarantees and caller behavior for
  the supported combination being assessed without requiring consumer changes.
- **Conditional:** safe only when a stated consumer behavior or capability holds.
- **Breaking:** the change violates a guarantee still in force, requires a
  supported consumer to change, or disrupts behavior a supported caller relies
  on. External usage can be unknown even when the violation is clear.
- **Unknown:** evidence is insufficient to classify the affected path. Name the
  missing guarantee, consumer, or check.

For independently deployed peers, check the combinations the support policy,
rollout, or rollback permits. An old caller using a new provider and a new caller
using an old provider may have different outcomes. For data that outlives a
release, include historical records and any older writer still allowed to save
newer data. Verify that a read, edit, and write preserves the values callers
expect to retain.

Check names, types, meanings, units, requiredness, defaults, validation, errors,
ordering, side effects, idempotency, authorization, limits, and promised timing.
An additive change is not automatically compatible: strict decoders may reject
new fields, exhaustive consumers may fail on new enum values, and scripts may
parse human-readable CLI output.

Prefer additive evolution only when the consumer contract permits it. Do not use
versioning as the first response to an unclear design, or maintain parallel
versions without support windows and removal criteria. When a breaking change is
necessary, identify the affected callers, their path to the replacement, the
support window, and a check that shows each caller has migrated. Use
`deprecation-and-migration` when the request includes planning or carrying out
that transition and the skill is available.

### 8. Check concerns specific to the boundary kind

Read only the relevant section of the [boundary checklist](references/boundary-checklist.md) for HTTP or
RPC, messages and events, libraries and plugins, CLI, UI components, or schemas
and configuration. Local project and protocol conventions take precedence over
generic examples.

### 9. Verify from the consumer side

Use the narrowest checks that prove the promised contract:

- schema, type, protocol, or command-help validation
- provider contract tests for success and failure behavior
- consumer or compatibility tests against supported clients
- negative tests for malformed, unauthorized, conflicting, and out-of-range input
- retry, idempotency, timeout, duplicate, ordering, and pagination tests when relevant
- executable examples or fixtures that match actual behavior
- generated-client or downstream build checks when the contract drives them
- documentation review against the implemented surface

Give each check a consumer entry point, input or action, and expected observable
result. For an implemented change, record which consumer versions or fixtures
you exercised and what happened. When a client or runtime is unavailable, name
the gap and the check that would resolve it. For a proposal, label checks as
planned.

### 10. Hand off the contract and decisions

Identify the artifact reviewed, proposed, or changed. Use the applicable fields
below for the handoff.

```md
Boundary: <name>
Contract artifact: <path or proposed format>
Compatibility: <per-consumer classifications, or no predecessor for a new contract>
Key decisions: <settled semantics and rationale>
Unresolved: <question, impact, owner or evidence needed>
Verification: <observed results, planned checks, or unavailable evidence>
Migration: <none, or link/next step>
```

Do not hide unresolved compatibility behind vague wording. State what is known,
what is assumed, and what blocks implementation or release.

## Red flags

- the contract was inferred from provider code alone without checking consumers
- a generated or synchronized artifact is edited instead of its source
- inputs, outputs, errors, defaults, or side effects remain implicit
- error messages are parsed because no stable error identifier exists
- transport, framework, persistence, or vendor types leak across the boundary
- absence, empty, null, default, duplicate, or retry semantics are ambiguous
- collection results have no limit, pagination, streaming, or ordering strategy
- an additive change is called safe without checking consumer tolerance
- versioning creates permanent forks without migration and removal criteria
- examples and documentation disagree with executable behavior

## Verification checklist

- [ ] The boundary, purpose, consumers, stability, and source of truth are explicit.
- [ ] Observed, required, proposed, and unknown behavior are distinguishable.
- [ ] Inputs, outputs, ownership, effects, errors, and recovery are documented.
- [ ] Names, defaults, nullability, units, identifiers, and unknown-value behavior are clear.
- [ ] Collections, updates, concurrency, retries, and idempotency are covered when relevant.
- [ ] For an existing contract, the evidence covers each affected consumer and
      supported version combination, or the handoff identifies the gap.
- [ ] Breaking changes have a migration path rather than only a new version label.
- [ ] Consumer-facing tests, examples, schemas, or a concrete verification plan cover the contract.
- [ ] The handoff records unresolved decisions and does not overstate certainty.
