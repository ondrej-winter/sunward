---
name: run-local-quality-gate
description: Discover and run the project's local formatting, linting, static analysis, test, and build checks before handoff.
metadata:
  version: "1.5.2"
  last-verified: "2026-12-24T13:08:58Z"
---

# Run Local Quality Gate

Use this skill when work is ready for validation or when the user asks to run the
project's local quality checks. Discover and use the commands already defined by
the project rather than inventing a new toolchain.

## Steps

### 1. Discover the project commands

Inspect the repository for documented or configured checks, such as:

- README or contributor instructions
- package, build, task, or make files
- continuous integration configuration
- pre-commit or hook configuration
- test, lint, format, type-check, static-analysis, or build scripts
- documented prerequisite or environment setup commands

Prefer documented aggregate commands when they exist. Also identify narrower
checks for the files or behavior changed so iteration can start with fast,
relevant feedback before expanding to the full gate.

Use the project's configured type, schema, or contract-check command when present,
and invoke it through the project's normal package, task, or environment runner
instead of assuming a global installation. If a required check has no selected
tool or command, require an explicit project- or technology-specific decision
rather than choosing tooling in this generic workflow. Do not silently replace an
established project command as part of unrelated work; report the mismatch and
keep migration explicit.

Check any setup steps against the request before installing dependencies,
updating lockfiles or modifying the runtime environment. Use documented or
user-approved setup only within the authorized scope. If required setup is
unavailable or out of scope, report the limitation before running dependent checks.

Inspect the commands and invoked hooks before execution, especially in an
untrusted checkout: tests, build backends and dependency lifecycle scripts run
project code. Use an isolated disposable environment without production
credentials or sensitive files for untrusted code. Do not weaken sandbox or
approval controls to make a gate run; report the unavailable check and continue
independent safe checks. Sanitize output before sharing diagnostics.

### 2. Decide the validation sequence

Use a sequence that gives fast feedback and avoids hiding failures. A typical
order is:

1. formatting or safe auto-fixes
2. linting or style checks
3. type checking or static analysis
4. focused tests for touched behavior
5. broader test suite
6. build, packaging, documentation, or integration checks when relevant

If a project documents a different required order, follow the project order.
Prefer non-interactive commands and avoid flags that would open pagers, watchers,
editors, or prompts unless the user explicitly requests an interactive workflow.

### 3. Run safe auto-fixes deliberately

Run established auto-fixes only when edits are in scope. Inspect the working
tree first and preserve unrelated edits, including those in the same file.
Use a narrower project-approved command when available. Inspect the resulting
diff against the starting state.

For a request only to run checks or review work, use check-only forms and
leave failures unchanged. Inspect aggregate commands for writes or external
effects before execution; an aggregate name does not override the requested
scope. If a formatter has only a write mode, run it against a disposable copy
with the same configuration and compare the result. Report formatting drift
as a failed check. If the copied environment cannot reproduce the gate, name
the unavailable check.

Do not use ad hoc flags to bypass the project's configured rules in the final
validation run.

### 4. Stop on failures and fix root causes

When a step fails:

- read the failure output before rerunning
- identify whether the failure is caused by the current change or existing drift
- fix the underlying issue when it is in scope
- rerun the failing command after the fix
- avoid moving to later checks when earlier failures invalidate the result

If a failure is unrelated or cannot be fixed within scope, report it clearly with
the command and relevant output.

### 5. Run the final gate before handoff

Before handoff, run the broadest practical project-approved quality gate after
any focused checks have passed. If the full gate is expensive or unavailable,
run the strongest available subset and state the limitation.

### 6. Summarize validation results

Record the commands that passed, failed, or were skipped. Include enough detail
for the next maintainer to reproduce the result.

Identify the workspace, tested revision or worktree state, working directory,
and material prerequisites. Report passed only when all required checks passed;
an observed failure remains failed, and missing required execution makes the
gate incomplete. List a strongest-available subset as partial evidence rather
than implying the full gate passed.

## Output checklist

- project-defined commands were discovered before running checks
- validation commands were non-interactive or any interactive requirement was explained
- safe auto-fixes were inspected when run
- failures were fixed or explicitly reported
- final validation command set is documented
- no checks were bypassed with unsupported flags in the final run
