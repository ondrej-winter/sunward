---
name: using-python-software-development-skills
description: Discover and invoke Python software development skills. Use when starting Python work or deciding which Python-specific implementation, validation, testing, or documentation skill applies.
metadata:
  version: "4.1.0"
  last-verified: "2026-12-08T19:56:11Z"
---

# Using Python Software Development Skills

Use this collection catalog when starting Python software development work or
when you need to discover Python-specific skills. It complements
`using-agnostic-software-development-skills`, which routes technology-independent
engineering workflows.

## Steps

1. Identify the Python-specific task and the requested result.
2. Consult `using-agnostic-software-development-skills` when the request also
   needs shared workflow routing and that collection is installed. A Python-only
   installation can select its local specialist directly.
3. Check the Python routing guide below before choosing implementation,
   validation, or documentation skills.
4. Prefer the most specific matching skill. Use shared skills for general
   workflow guidance and this collection for Python mechanics. If no specialist
   matches, work from the request and the project's existing conventions.
5. Confirm the selected skill is available and read its execution requirements.
   If unavailable, report the missing capability and continue only independent
   work supported by the request and available instructions; do not invent the
   missing procedure or count skipped execution as complete.

Routes select workflows whose own triggers match; they do not activate every
listed skill. Preserve the request's edit/review scope and pass canonical paths,
settled port contracts, unresolved decisions, and validation evidence through
feature-to-port-to-adapter handoffs. A complete feature needs integration evidence
beyond the completion of its individual port and adapter procedures.

Use this Python routing guide:

```text
Python task arrives
- Creating a hexagonal Python application with the shelf's uv and GitHub Actions scaffold: bootstrap-python-app
- Verifying or repairing what consumers install from a wheel or source distribution: verify-python-distribution
- Upgrading dependencies or an interpreter, or changing supported Python versions: python-upgrade-dependencies
- Implementing or fixing task lifetimes, concurrency limits, or cancellation with asyncio: python-async-concurrency
- Adding an end-to-end hexagonal feature: follow the owning slice and verify the wired entry point
- Adding an application boundary: python-add-port
- Building or refactoring an extensible multi-feature product CLI: python-build-extensible-cli
- Adding environment-backed configuration: python-add-env-settings-adapter
- Adding an individual HTTP, CLI, event, persistence or other adapter: python-add-adapter
- Splitting a growing Python module or package: split-python-module
- Writing or refactoring pytest-native tests in a project that uses pytest: write-pytest-tests
- Adding Python docstrings or useful comments: write-python-docstrings
```

## Skill selection notes

- For a multi-file feature, use `incremental-implementation` when available.
  Route an open question about slice ownership or dependency direction to
  `hexagonal-vertical-slices` when installed. With Python skills alone, use
  a neighboring slice as a guide. Confirm a focused test fails for the new
  behavior, then implement the use case in its owning package. Reuse existing
  boundaries, wire the use case into the entry point, and verify both success
  and failure through that entry point.
- Use `python-add-port` before `python-add-adapter` when the application-layer
  boundary does not already exist.
- Use `python-build-extensible-cli` when a shared product CLI shell needs
  multiple feature-owned command contributions; use `python-add-adapter` for an
  individual CLI adapter.
- Use `python-add-env-settings-adapter` for configuration sourced from
  environment variables, `.env` files, or runtime settings objects.
- For an upgrade, verify the affected operation on the supported interpreters.
  When the change also affects what users install, pass the resulting artifacts
  and supported versions to `verify-python-distribution` if available.
- Use `write-pytest-tests` for pytest fixtures and assertions. For a suite-wide
  coverage decision, route to `risk-based-test-strategy` when installed.

## Project validation

Read the target project's `AGENTS.md` and executable task definitions for its
formatting, linting, type-checking, test, and complete quality-gate commands.
Run focused checks during development and the required project gate before
handoff. Keep command details in those project-owned sources rather than loading
separate skills to invoke tools. Preserve the configured tools, targets, and
options; report unavailable checks without claiming they passed.
If a required command or tool is undefined, report the gap rather than selecting
or installing tooling as part of validation.
