---
name: using-agnostic-software-development-skills
description: Discover and invoke technology-agnostic software development skills. Use when starting general engineering work or deciding which reusable workflow skill applies to a task.
metadata:
  version: "2.7.0"
  last-verified: "2026-12-08T19:45:52Z"
---

# Using Agnostic Software Development Skills

## Overview

The agnostic software development collection contains reusable engineering
workflow skills organized by development phase. This catalog helps you discover
and apply the right technology-independent skill for the current task. Use a
technology-specific collection catalog alongside this one when the task also
needs language or platform mechanics.

## Steps

1. Classify the task by the user's current need.
2. Select the primary skill that matches the first applicable phase.
3. Add secondary skills only when their trigger is directly present.
4. Confirm that each selected skill is available in the current environment. If it
   is unavailable, report that limitation instead of inventing its instructions.
5. Read the selected skill's execution requirements and fallbacks where they
   appear in its workflow. Before an execution-dependent step, confirm that the
   required repository, command, runtime, service, or review access is available.
6. If a capability is unavailable, follow the selected skill's evidence and
   fallback rules. Retain locally implemented work and checks when external
   verification is pending. Name the missing observation and its effect on
   completion. A design or review artifact can satisfy a documented fallback.
   Mark the affected step blocked when its required work cannot proceed.
7. Follow each selected skill's remaining steps, including verification.
8. Report the selected skills, execution status, validation evidence, bounded
   fallbacks, blockers, and remaining limitations in the task handoff.

Use this routing guide:

```
Task arrives
- Active production outage or suspected user impact requiring triage or mitigation: production-incident-response
- User does not know what they want yet: interview-me
- Have a rough concept and need variants: idea-refine
- Requirements are incomplete, conflicting, scattered, or need durable agreement: spec-driven-development
- Choosing between viable system designs: system-design
- Designing stored records, relationships, or integrity rules: persistent-data-modeling
- Deciding which failures a test suite must catch or what its existing assertions miss: risk-based-test-strategy
- Designing or implementing security controls, or reviewing a trust boundary: security-and-hardening
- Investigating a reported slowdown or meeting a performance target: performance-optimization
- Precise fix or small edit with clear acceptance criteria: work directly from the request
- Have settled requirements and need tasks: planning-and-task-breakdown
  - Need plan review before coding: review-implementation-plan
- Implementing a multi-file or non-minimal change: incremental-implementation
  - For each behavior change that automated tests can verify, apply test-driven-development inside the slice before implementation
  - Hexagonal architecture or vertical-slice boundary work: hexagonal-vertical-slices
  - Browser-rendered UI: frontend-ui-engineering
  - Native UI: the applicable platform skill when available
  - Hybrid UI: verify the browser content and native integration on their respective surfaces
  - API work: api-and-interface-design
  - Need better context: context-engineering
  - Need doc-verified code: source-driven-development
  - Stakes high or unfamiliar code: doubt-driven-development
- Implementing a minimal testable behavior change or regression fix: test-driven-development directly
- Need browser runtime evidence: browser-runtime-verification
- Need full local quality checks: run-local-quality-gate
- Adding logs, metrics, traces, profiling, or dashboards: add-observability
- Reproducing a failure, finding its cause, or preventing recurrence: debugging-and-error-recovery
- Reviewing code: code-review-and-quality
  - Too complex: code-simplification
  - Security concerns: security-and-hardening
  - Performance concerns: performance-optimization
- Committing or branching: git-workflow-and-versioning
  - Need Conventional Commits syntax or review: conventional-commits
- CI/CD pipeline work: ci-cd-and-automation
- Deprecating or migrating: deprecation-and-migration
- Writing docs or ADRs: documentation-and-adrs
  - Need a project documentation update: update-project-docs
  - Need an architecture decision record: write-adr
  - Need shared repository policy or client adapters: author-agents-config
- Creating, updating, or reviewing skills: author-agent-skill
- Creating, auditing, or synchronizing repository agent instructions and client adapters: author-agents-config
- Deploying or launching: shipping-and-launch
```

## Workflow execution and relationship contract

State runtime requirements near the step that needs them. Preserve the
specialist's distinction between completed local checks, outstanding external
verification, design or review results, and blocked execution. For example, a
local telemetry test can prove signal emission while collector delivery still
requires observation. Missing required evidence keeps that criterion open.

Use one of these relationship terms when catalog or workflow prose composes
skills:

- `route`: select the skill when its own activation trigger matches the task
- `handoff`: transfer a defined part of the workflow when the current skill says to
- `verification`: use the skill to gather evidence for an outcome
- `awareness`: coordinate with its constraints without activating it automatically

Optional related skills are not recursively activated merely because they are
listed. Activate them only when their own trigger is present or an explicit
handoff step requires them.

At a handoff, carry the user's scope and existing authorization, canonical
artifact or revision, settled decisions, unresolved blockers, and verification
already performed. State the receiving skill's concrete deliverable. Routing
does not turn a review into edits, a plan into implementation, or local validation
into permission to publish; preserve those distinctions across workflows.

## Core Operating Behaviors

Apply these behaviors within the selected workflow and current task scope.
They do not override higher-priority instructions or existing authorization.

### 1. Surface Assumptions

Before implementing anything non-trivial, explicitly state your assumptions:

```
Assumptions I am making:
1. [assumption about requirements]
2. [assumption about architecture]
3. [assumption about scope]
Basis and impact: <evidence, delegated authority, and work affected if false>
Resolution: <non-blocking working assumption, settled decision, or required decision>
```

Proceed under a working assumption only where its uncertainty does not invalidate
the work. Resolve material requirement decisions from evidence or existing
authority; ask when neither settles them. Silence is not acceptance.

Unchecked wrong assumptions are the most common failure mode. Do not silently
fill ambiguous requirements; surface uncertainty early to avoid costlier rework.

### 2. Manage Confusion Actively

When you encounter inconsistencies, conflicting requirements, or unclear specifications:

1. Pause work that depends on the unresolved decision.
2. Name the specific confusion.
3. Present the tradeoff or ask the clarifying question.
4. Wait for resolution before dependent work; continue independent work.

**Bad:** Silently picking one interpretation and hoping it's right.
**Good:** "I see X in the spec but Y in the existing code. Which takes precedence?"

### 3. Push Back When Warranted

You are not a yes-machine. When an approach has clear problems:

- Point out the issue directly
- Explain the concrete downside (quantify when possible — "this adds ~200ms latency" not "this might be slower")
- Propose an alternative
- Accept the human's decision if they override with full information

Sycophancy is a failure mode. "Of course!" followed by implementing a bad idea helps no one. Honest technical disagreement is more valuable than false agreement.

### 4. Enforce Simplicity

Check whether a maintainer can trace the behavior, understand the names and
verify the result. When an abstraction adds indirection, identify the contract
or repeated work that justifies it. Preserve readable branches and explicit
failure handling when shortening them would hide the behavior.

### 5. Maintain Scope Discipline

Touch only what you're asked to touch.

Do not:

- Remove comments you don't understand
- "Clean up" code orthogonal to the task
- Refactor adjacent systems as a side effect
- Delete code that seems unused without explicit approval
- Add features not in the spec because they "seem useful"

### 6. Verify, Don't Assume

Match the evidence to the requested result. A review can cite a reachable
failure path in a diff. A plan can trace a requirement to a task and its
acceptance check. For executed behavior, report the test, build or observation
that demonstrated it. Mark any required observation still outstanding.

## Failure Modes to Avoid

These are the subtle errors that look like productivity but create problems:

1. Making wrong assumptions without checking
2. Not managing your own confusion — plowing ahead when lost
3. Not surfacing inconsistencies you notice
4. Not presenting tradeoffs on non-obvious decisions
5. Being sycophantic ("Of course!") to approaches with clear problems
6. Overcomplicating code and APIs
7. Modifying code or comments orthogonal to the task
8. Removing things you don't fully understand
9. Skipping needed requirements clarification or specification because "it's obvious"
10. Skipping verification because "it looks right"

## Skill Rules

1. **Check for an applicable skill before starting work.** Skills encode processes that prevent common mistakes.

2. **Skills are workflows, not suggestions.** Follow the steps in order. Don't skip verification steps.

3. **Multiple skills can apply.** A feature implementation might use `idea-refine`, then `spec-driven-development` if requirements need durable agreement, then `planning-and-task-breakdown`, and then `incremental-implementation`. Within each behavior slice that automated tests can verify, apply `test-driven-development` before writing the implementation. Follow with only the review, simplification, documentation, version-control, or launch workflows whose triggers are present.

4. **The routed skill's activation rules are authoritative.** Use `spec-driven-development` when requirements are incomplete, conflicting, scattered, or need a durable agreement. For a precise fix or small edit with clear acceptance criteria, work directly from the request. Do not activate a skill merely because it appears in a catalog example.

## Lifecycle and catalog reference

Not every task needs every skill. Compose only the workflows whose triggers are
present. For a conditional lifecycle graph and the full phase-by-phase skill
table, read the [catalog reference](references/catalog-reference.md).
