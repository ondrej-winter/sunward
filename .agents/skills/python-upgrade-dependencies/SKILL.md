---
name: python-upgrade-dependencies
description: Upgrade dependencies, change a development or deployment interpreter pin, or revise supported Python versions in an existing project. Use for targeted lockfile updates, dependency bound changes, and adding or retiring a runtime. Verify the resolved graph and the behavior affected by the upgrade.
metadata:
  version: "1.0.0"
  last-verified: "2026-12-08T19:56:11Z"
---

# Upgrade Python Dependencies and Interpreter Support

## 1. Identify the change and its consumers

Read the project's instructions, dependency declarations, generated locks or
constraints, build configuration, CI matrix and deployment pins. Identify the
package manager, resolver version, configured indexes and any direct URL, VCS
or workspace sources. Record the current versions and find the code, tool or
build step that uses the dependency. For a transitive package, trace which
requirement brings it in. Preserve unrelated working-tree changes.

Identify which change the user requested. For a review or plan, use the steps
below to propose bounds, affected consumers and checks before execution.

- A lock-only refresh selects newer versions already allowed by the declarations.
- A new required API or dropped dependency version may change the range declared
  for consumers. Keep runtime requirements, extras, development groups and
  build-system requirements in their existing roles.
- An interpreter upgrade may change a development or deployment pin, add a
  supported runtime, or retire the previous floor. Determine which consumers
  are affected before changing the project's `requires-python`. A developer
  moving to a newer Python can still support users on an older interpreter.

Check upstream release or migration notes for the versions involved. Identify
affected calls, behavior, dependency bounds and supported interpreters. Trace
environment markers and extras that select different dependencies by platform
or interpreter. [Project metadata](https://packaging.python.org/en/latest/specifications/pyproject-toml/#requires-python)
and [dependency specifiers](https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers)

## 2. Make the smallest resolution that meets the request

Use the project's package manager and existing sources. When a declaration must
change, edit its canonical input and regenerate its lock or constraints with
the project's resolver. For a project without a lock, resolve the supported
installation profiles in disposable environments. Preserve private index
assignments, direct-source revisions and integrity checks outside the intended
change. If the configured source cannot supply a compatible candidate, identify
the unavailable version or artifact and the environment that needs it.
[uv package indexes](https://docs.astral.sh/uv/concepts/indexes/#searching-across-multiple-indexes)

For example, if the requested PyYAML version is 6.0.3 and the project already
allows it, run `uv lock --upgrade-package 'pyyaml==6.0.3'` from the uv project
root. Inspect the diff for added or removed packages, transitive version changes,
marker branches, sources and artifact changes. Trace each unexpected change to
the parent requirement or resolver setting that caused it. Correct any
unrelated refresh and regenerate from the original lock. Preserve the user's
pending dependency changes when choosing that baseline. If resolution fails,
report the conflicting requirement and supported environment it affects.
[uv targeted upgrades](https://docs.astral.sh/uv/concepts/projects/sync/#upgrading-locked-package-versions)

For an interpreter change, reconcile the support declaration, documented
support, development pin, CI images, deployment runtime and lint/type targets
according to the role of each. Keep the oldest supported runtime able to parse
and run the code. Review markers, native wheels or source-build prerequisites
where they affect installation on a supported platform.

## 3. Verify the affected behavior in clean environments

Select the changed runtime and relevant retained versions, including the
supported floor when it could regress. For each, use an empty environment,
install the intended profile and confirm the interpreter and installed package
versions. Exercise relevant extras or marker branches. For a locked project,
check lock freshness and install from the reviewed resolution. In uv, use
`uv sync --locked` with the project's group and extra selection.
[uv lock freshness](https://docs.astral.sh/uv/concepts/projects/sync/#checking-the-lockfile)

Run the real operation that uses the changed dependency. For example, after a
parser upgrade, feed a representative document through the application's parser
entry point and assert the resulting values or error. For a development tool,
run its actual project check. Follow with the project's relevant existing gates.
If a library keeps an older dependency minimum while adopting a newer API,
test the promised minimum or revise the bound to match demonstrated support.
If retiring a Python version, check that installation metadata expresses the
new floor and a supported runtime still installs and runs the affected path.

Report the declared and resolved changes, why any transitive packages moved,
and which interpreter, platform, installation profile and behavior you actually
exercised. If the required interpreter, artifacts, source access or compatible
runner is unavailable, complete the declaration and graph review you can support.
Name the missing environment and the exact installation or behavior check still
pending.
