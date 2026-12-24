---
name: idea-refine
description: Refine raw ideas into actionable concepts through divergent exploration, convergent evaluation, assumption testing, and a final one-page brief. Use when an idea is vague, over-scoped, solution-led, or needs pressure-testing before planning or implementation.
metadata:
  version: "2.1.1"
  last-verified: "2026-12-24T13:08:58Z"
---

# Idea Refine

Use this skill when the user has an idea but not yet a sharp concept worth
planning or building. The goal is to help the user widen the option space, choose
a promising direction, surface the assumptions that could kill it, and leave with
a concise artifact that supports the next decision.

## When to use this skill

Use this skill when:

- the idea is promising but vague
- the user is anchored on a solution before the problem is clear
- several possible directions exist and the user needs help choosing
- the proposed concept or MVP needs pressure-testing
- the user asks to ideate, refine an idea, or sharpen a concept

Do not use this skill when:

- the user needs a direct implementation of a clear request
- the task is a mechanical edit, bug fix, rename, or formatting pass
- the user has already provided a validated concept and wants execution planning
- there is no live user available to answer clarifying questions

When a user asks to stress-test an implementation plan for sequencing,
dependencies or verification, select `review-implementation-plan` if available.
If it is unavailable, identify the plan review still needed.

Use `interview-me` first when the underlying intent is still uncertain or the
request may be a conventional proxy for a different outcome. Use this skill when
the intent is understood but the concept, options, assumptions, or MVP boundary
need refinement. Use `spec-driven-development` after the user confirms the chosen
direction and the work needs concrete requirements, success criteria, and an
implementation plan.

## Steps

### 1. Frame the idea

Restate the idea as a clear problem opportunity, preferably in this form:

```text
How might we <create outcome> for <specific user> without <key constraint or trade-off>?
```

Use the brief and available project evidence first. Ask only the sharpening
questions needed to fill remaining gaps, typically three to five for a raw idea.
Do not proceed until you understand at least:

- who the idea is for
- what success would look like
- which constraint matters most

Useful questions include:

- Who has this problem right now?
- What are they doing today instead?
- What would make this meaningfully better than the current workaround?
- Why now?
- What must stay small, cheap, fast, private, compatible, or simple?

If you are working inside an existing project, inspect relevant files and patterns
before generating directions. Treat the current architecture, data model,
interfaces, and team conventions as both constraints and sources of leverage.

### 2. Expand the option space

Generate five to eight distinct idea variations. Each variation should explain why
it exists, not just what it is.

Use lenses such as:

- inversion: what if the opposite approach worked better?
- simplification: what is the version that is ten times smaller?
- constraint removal: what would change if budget, time, or technology were not
  limiting?
- constraint addition: what if it had to work in one day, with one feature, or
  without the obvious tool?
- audience shift: what changes for a different or narrower user?
- combination: what adjacent idea makes this stronger?
- expert lens: what would a domain expert find obvious that outsiders miss?

Use the [frameworks reference](references/frameworks.md) for additional ideation lenses. Select the few that
fit the idea; do not run every framework mechanically.

### 3. Converge on directions

After the user reacts to the variations, group the strongest options into two or
three distinct directions. Each direction should represent a real strategic
choice, not a minor feature variation.

Evaluate each direction against:

- user value: who benefits, how much, and how often?
- feasibility: what is hard technically, operationally, legally, or socially?
- differentiation: why would someone choose this over the current workaround?

Use the [refinement criteria](references/refinement-criteria.md) for the fuller rubric when the trade-off is
not obvious.

Be honest rather than merely supportive. If a direction is weak, give specific
reasons and offer a sharper alternative.

### 4. Audit assumptions

Before recommending a direction, name the assumptions behind it.

For each serious direction, identify:

- what must be true for it to work
- what could kill it
- what can be ignored for now
- the smallest practical test for the riskiest assumption

Prefer assumptions that can be validated through direct user behavior, interviews,
manual prototypes, concierge tests, or small code spikes. Avoid treating internal
confidence as validation.

### 5. Produce the one-page brief

Record the selected direction and its basis in the brief. If the user asks for
a draft before choosing, label the recommendation provisional and include the
open decision. Produce a concise Markdown brief:

```md
# <Idea Name>

## Problem Statement

<One-sentence How Might We framing.>

## Recommended Direction

<Chosen direction and why. Keep this to two or three short paragraphs.>

## Key Assumptions to Validate

- [ ] <Assumption and proposed test>
- [ ] <Assumption and proposed test>
- [ ] <Assumption and proposed test>

## MVP Scope

<Minimum version that tests the core assumption. Include what is in and out.>

## Not Doing and Why

- <Cut scope> — <reason>
- <Cut scope> — <reason>
- <Cut scope> — <reason>

## Open Questions

- <Question that must be answered before building>
```

The `Not Doing and Why` section is mandatory. It turns focus into explicit
trade-offs and prevents a good idea from becoming a bloated plan.

For a requested file, save the brief at the supplied or established location.
For a conversational request, return it inline. If the user wants a file and
the destination is unclear, suggest `docs/ideas/<idea-name>.md`.

## Optional helper

The optional [idea directory helper](scripts/idea-refine.sh) requires a POSIX
shell and a trusted Python 3.6+ interpreter on `PATH`. It runs Python with
[`-I -S`](https://docs.python.org/3/using/cmdline.html#cmdoption-I) to keep
workspace modules, `PYTHONPATH` and site customizations out of its imports.
Resolve its absolute path from the installed skill directory, then run
`sh <skill-directory>/scripts/idea-refine.sh [directory]` from the target workspace.
Use it only when persisting briefs is already authorized. Without a suitable
interpreter, create the authorized directory with available tools.

Omitted or empty `directory` means `docs/ideas`; relative paths resolve against
the working directory. Success exits 0 and writes one JSON object on stdout:
`{"status":"ready","directory":"docs/ideas"}`. The directory field preserves
the selected path, rather than returning a canonical absolute path. Repeated
runs retain existing contents. Extra arguments exit 2; filesystem failures exit
1, with diagnostics on stderr and no success object. Missing Python is a shell
startup failure. A failed creation may leave parent directories; inspect them
before cleanup. The helper creates no brief and confirms no product decision.

Pass at most one argument. Parse JSON instead of depending on whitespace or
literal escaping.

## References

- Read the [frameworks reference](references/frameworks.md) when more ideation lenses are needed.
- Read the [refinement criteria](references/refinement-criteria.md) for difficult convergence trade-offs.
- Read the [examples](references/examples.md) when calibrating session flow or brief depth.

## Red flags

- generating many shallow ideas instead of five to eight considered variations
- skipping the target user or success criteria
- treating the first plausible solution as the recommendation
- avoiding hard feedback because the user seems excited
- producing a build plan before assumptions are surfaced
- omitting the `Not Doing and Why` section
- ignoring existing codebase constraints when refining a project-specific idea
- treating a saved draft as approval of its proposed direction

## Verification

- the idea was reframed as a clear problem opportunity
- the target user, success criteria, and binding constraint are known
- multiple directions were explored before converging
- weak directions were challenged with specific reasons
- hidden assumptions and validation tests were listed
- the recommended MVP tests the riskiest assumption first
- the final brief includes a concrete `Not Doing and Why` section
- the user confirmed the direction before any implementation planning began
