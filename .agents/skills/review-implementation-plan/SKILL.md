---
name: review-implementation-plan
description: Review and update an existing implementation plan for completeness, ambiguity, sequencing, risks, dependencies, validation, readiness labeling, and handoff before coding.
metadata:
  version: "1.5.0"
  last-verified: "2026-12-24T13:08:58Z"
---

# Review Implementation Plan

Use this skill before implementation begins, after an implementation plan exists
or is being proposed for a non-trivial change. The goal is to catch ambiguity,
missing work, unsafe sequencing, and validation gaps before code or content
changes begin.

When available, use `spec-driven-development` first if the plan lacks clear
requirements, success criteria, assumptions, or scope boundaries. Use
`planning-and-task-breakdown` first if requirements are clear but the plan needs
decomposition into ordered, verifiable implementation tasks.

## When to use this skill

Use this skill when:

- a plan spans multiple files, modules, systems, or teams
- implementation order affects safety or reviewability
- dependencies, migrations, data changes, or compatibility risks exist
- testing and validation strategy need to be explicit
- the user asks for deep planning, audit, or review before coding

For simple one-file edits, use only the relevant parts and keep the review brief.

## Expected output

Review and update the existing implementation plan in place. Preserve valid
content, decisions, task identifiers, and completed progress while making the
smallest revisions needed to resolve gaps in scope, sequencing, dependencies,
risks, ownership, validation, and handoff.

Honor an explicit review-only or no-edit request: return findings and proposed
revisions without changing the plan. For a supplied inline plan, return the
reviewed revision inline unless a destination is already authorized; do not
require a file merely to review the supplied content.

Use the plan path supplied by the user or established by repository context. Do
not assume a filename or invent a repository path. For a review of a missing
plan, ask for the artifact. When the request includes plan creation and the
requirements are clear, use `planning-and-task-breakdown` to create it.

Record unresolved decisions explicitly in the plan. Preserve the project's
lifecycle vocabulary and apply its transition rules. Name the task IDs that can
proceed in the recorded state. When the project has no lifecycle, use one of
these readiness labels:

- `Ready`: the plan is specific enough to implement with known validation
- `Needs revision`: the plan has gaps, but they can be resolved without changing
  the core goal
- `Blocked`: the next executable work needs a missing decision, requirement,
  dependency, or permission; name the condition that unlocks it

Match `planning-and-task-breakdown` readiness semantics. Identify affected task
IDs so a downstream blocker does not freeze independent ready work. Readiness
describes the plan's executability, not permission for external actions or proof
that implementation has passed its checks.

After updating the plan, return a concise handoff organized as:

1. project lifecycle state or default readiness label, rationale and executable task IDs
2. plan path and sections changed
3. unresolved questions and decisions, with an owner when known
4. required validation checks
5. deferred work

When a finding cannot be resolved safely, add it to the plan as an explicit
question, blocker, risk, or deferred item. Distinguish missing plan evidence from
reviewer uncertainty, and do not invent repository paths, commands, owners, or
requirements.

## Steps

### 1. Confirm the goal and scope

Restate the requested outcome in concrete terms. Identify:

- what will change
- what will not change
- where the plan, specification, issue, or decision record lives
- who or what is affected
- assumptions that need confirmation
- constraints from architecture, compatibility, policy, or tooling

Ask clarifying questions before implementation when scope or constraints are
unclear.

### 2. Check file and ownership specificity

A good plan should identify the likely files, modules, components, or documents
that need work. For each important target, check whether the plan explains:

- why it is in scope
- what kind of change is expected
- whether it is source, generated, synced, or derived content
- whether there are ownership or portability constraints
- whether another source of truth should be edited instead

### 3. Check interface and dependency impact

Review whether the plan accounts for affected public surfaces, contracts, and
callers.

Look for:

- API, command, schema, event, configuration, or data format changes
- dependency additions, removals, or version constraints
- migration, compatibility, or rollback implications
- generated files, documentation, or examples that must stay aligned
- security, privacy, or operational implications
- source-of-truth or ownership decisions that should be settled before editing

### 4. Check sequencing and reviewability

Trace each task and checkpoint to the artifact or condition it needs to start
and finish. Flag missing IDs and cycles, including a parallel branch whose
acceptance needs wiring supplied only by the later integration task. Check
that concurrent tasks have compatible write boundaries and a combined check.

Ensure the implementation order reduces risk and keeps review manageable.

Prefer sequences that:

1. establish or confirm source-of-truth decisions
2. add tests or validation coverage where useful
3. make the smallest coherent implementation changes
4. update docs, generated files, and metadata
5. run focused validation before broader validation
6. summarize deferred work explicitly

Flag plans that mix unrelated refactors with behavior changes or attempt too much
in one pass.

### 5. Check test and validation strategy

Verify that the plan names the checks that prove the work is complete. Consider:

- unit, integration, end-to-end, contract, snapshot, or manual checks
- linting, formatting, type checking, static analysis, build, or docs checks
- migration or compatibility validation
- failure cases and regression coverage
- project-defined commands and what to do if an expected check is unavailable

A plan should distinguish focused iteration checks from final handoff checks.
Trace each requirement to an observable criterion and its check. If a revision
invalidates earlier evidence, identify the affected IDs and reopen those items
when editing. Preserve progress on unaffected items.

### 6. Check risks and fallback options

Identify material risks and how the implementation should respond.

Common risks include:

- unclear ownership or source of truth
- accidental breaking changes
- large review surface
- flaky or expensive validation
- hidden generated artifacts
- data loss, security, privacy, or operational exposure

For each significant risk, note a mitigation, fallback, or question.

### 7. Update the plan and report the result

For an editable plan, apply findings directly to its file or supplied inline text:

- preserve valid requirements, decisions, task identifiers, and progress state
- clarify ambiguous text only when repository evidence supports the revision
- add omitted tasks, dependencies, risks, validation, or handoff information
- record unresolved questions without guessing their answers
- reorder tasks only when the dependency or safety rationale is clear
- record readiness using the project's lifecycle or the default labels above
- do not implement any task from the plan

Re-read the updated plan and verify that it represents the findings accurately.
Use the handoff format under Expected output, including the intended
implementation owner or audience when relevant, unresolved blockers, and deferred
backlog items that should not block the first pass.

Do not recommend affected tasks while their blocking questions remain unresolved.
Return the readiness decision to the caller. A plan-only request ends at this
handoff. In an already authorized implementation workflow, the caller can
resume ready tasks subject to the project's actual approval requirements.

## Output checklist

- goal, scope, and non-goals are clear
- target files or modules are specific enough to act on
- dependencies and public interfaces are accounted for
- implementation sequence is reviewable
- validation strategy is explicit
- risks, fallback options, and deferred work are documented
- the identified plan was updated in place or inline, or an explicit review-only
  request received findings without edits
- valid existing content, task identifiers, and progress state were preserved
- unresolved questions were recorded without invented answers
- review findings are reflected in the revised plan, or in the requested
  review-only report when edits are excluded
- the updated plan was re-read after editing
- the recorded state and executable tasks follow the applicable lifecycle
- no implementation work was started
