---
name: system-design
description: Compare software architecture options and recommend a system design when component boundaries, data ownership, deployment topology, or coordination are still open. Use the project's workload, failure scenarios, and operating constraints to explain the trade-offs.
metadata:
  version: "1.0.0"
  last-verified: "2026-12-08T19:45:52Z"
---

# System Design

Use this skill when the outcome is understood and a structural choice remains
open, such as where work runs, which component owns data, or how independently
deployed components coordinate. Return a recommendation with the trade-off
that determines it and the evidence that could change it. Match the requested
format and detail to the scope of the decision.

## 1. Frame the decision

Name the operation, who depends on it, and the decision that would let the team
proceed. Trace the existing path through code, deployment configuration, or
operational evidence when available. For a new system, start from the required
user flow and the resources the project can operate.

Identify the constraints that could select or eliminate a design. For example,
what must a caller see if a process stops after accepting a request? What load
must the design sustain, and who can operate it? Give each binding constraint
its source. Label workload estimates and proposed targets as assumptions until
measured or agreed.

## 2. Compare viable designs against the same scenarios

Include the current design or its smallest feasible extension when it can meet
the outcome. Describe each credible alternative just far enough to trace one
normal path and the failure or change most likely to distinguish the options.
Identify who owns state, where a result becomes durable, and what callers and
operators can observe or recover when those details affect the decision.

Compare each option under the same workload, guarantees, and operating
conditions. Consider the cost of the transition as well as running the result.
Explain which constraint rules out an option, which differences matter, and
which unknown could reverse the ranking. If only one option satisfies a
binding constraint, show how it does so and why the others fail.

## 3. Check the assumption that drives the choice

Use existing measurements, deployment behavior, documented guarantees, or
representative tests to check the decisive claim. Cite what each source
actually establishes. When a small experiment is appropriate and within
scope, define its input, observation, and decision rule before running it.

If repository access, representative data, or a suitable environment is
unavailable, compare what the supplied evidence supports. Give the exact
observation needed to settle the rest and how each outcome affects the choice.
Where priorities conflict and the requester has retained that decision, identify
the trade-off for them. A conditional recommendation can still guide the work.

## 4. Hand off the recommendation

State the preferred design, its decisive advantage, its main cost, and the
conditions under which another option would win. Identify any material
assumptions, the checks already observed, and any checks still needed. Mark the
decision as proposed or accepted according to the user's instruction, delegated
authority, or existing decision record.

If the choice is settled and the request calls for a durable record, hand off
the decision and its rationale to `write-adr` when available. For authorized
implementation planning, hand off the chosen design, constraints, and pending
checks to `planning-and-task-breakdown` when available. The comparison itself
can be delivered inline.

## Example

Each accepted export must produce one published result even if the request
process restarts. The team is deciding where exports should run. Both options
can persist a job before acknowledging the request and resume unfinished jobs
after a restart. Publishing under a stable job key can make replay safe if the
destination enforces uniqueness for that key.

A consumer in the existing application shares its resources and deployment
cycle. A separate worker can have its own CPU budget and release schedule, at
the cost of another deployment to operate.

If representative peak-load evidence shows the shared consumer meets the
request latency target and export deadline, prefer it for its lower operating
cost. If exports exhaust the application's CPU budget, compare the isolated
worker under the same load. In an authorized test environment, stop each design
after it writes the export and before it records completion. Verify that resuming
the job leaves one published result. Without those observations, report performance
and recovery as open checks.
