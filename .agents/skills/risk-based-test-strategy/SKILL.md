---
name: risk-based-test-strategy
description: Design or audit a test suite around the failures that matter to users and operators. Use when deciding what to test across a feature, release, or system, finding consequential gaps in existing coverage, or prioritizing checks under a time or runtime budget.
metadata:
  version: "1.0.0"
  last-verified: "2026-12-08T19:45:52Z"
---

# Risk-Based Test Strategy

Deliver a prioritized account of which failures the suite can detect, where
evidence is weak, and which checks would close the most important gaps. Deliver
the strategy in the requested format. Change the suite only when the request
includes implementation. For a request to implement one behavior
test-first or to run configured checks, route to `test-driven-development` or
`run-local-quality-gate` respectively when available.

## Steps

1. **Identify the outcomes at risk.** Scope the feature, release, or system
   under review. Follow critical user and operator journeys through their actual
   entry points. Use promised behavior, supported environments, recent changes,
   or past failures to describe what could go wrong and who would be affected.
   Include recovery or compatibility paths when a failure there has a distinct
   consequence.

2. **Trace each risk to existing evidence.** Locate the relevant check and
   read its setup, action, and assertion. Ask whether the named regression
   could occur while that assertion still passes. Inspect fixtures, doubles,
   entry points, and the environments where the check actually runs. Use
   coverage reports to locate code worth examining, then confirm what its
   tests actually assert. Cite a run and revision when available. Distinguish
   an inspected assertion from an observed result.

3. **Choose the smallest check that can expose each material gap.** Specify the
   starting state, triggering action, expected observable outcome, and required
   boundary. Use an isolated check for a rule. Exercise the real interface,
   storage engine, built artifact, or runtime when that is where the failure
   occurs. Use a whole journey when its wiring or user interaction supplies
   evidence narrower checks cannot provide. Reuse an adequate check. When
   proposing to consolidate overlapping tests, identify how each distinct
   assertion and boundary would remain covered.

4. **Prioritize the work.** Put consequential, plausible failures with weak
   evidence first. Weigh change frequency, earlier incidents, and recovery
   cost against the setup, running time, maintenance, and reliability of each
   proposed check. State the reason for the order. Place a check where its
   result can inform the relevant decision, such as during local development,
   before merge, or against a release candidate.

5. **Return a decision for each priority outcome.** Give the failure and
   consequence, current evidence and its limits, and the recommended check
   with its pass condition. Identify where existing evidence suffices and
   what risk remains if a proposed check is deferred. If only requirements
   are available, produce a provisional strategy and mark current coverage
   unknown. If a necessary environment is unavailable, state which result
   still needs observation. A useful audit may conclude that no additional
   checks are warranted.

## Example

A release promises that a newly installed command prints its version. The
parser test supplies a version string and asserts the exact output. It can
catch formatting changes while still passing if the package omits the launcher.
Keep that test. Recommend a release check that installs the built artifact in an
empty environment, invokes the advertised executable from outside the source
tree, and asserts a successful exit and the packaged version on standard
output. Prioritize this check before publication because every new installation
depends on the launcher. Until the built artifact is exercised, this is a
proposed check.
