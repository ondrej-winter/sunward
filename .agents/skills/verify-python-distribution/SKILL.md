---
name: verify-python-distribution
description: Verify or repair an existing Python package as installed from its wheel or source distribution. Use when an import, entry point, bundled resource, extra, or type contract works in the checkout but fails for consumers, or when reviewing what a release artifact actually ships.
metadata:
  version: "1.1.0"
  last-verified: "2026-12-24T13:09:54Z"
---

# Verify a Python Distribution

Work from the package a consumer receives. A verification request produces
findings and evidence. For an authorized repair, correct the packaging source
and repeat the consumer check with a fresh build. Use the project's existing
build backend and supported installer.

## Steps

1. **Identify the promise and the artifact.** Read the project's packaging
   configuration, release instructions, and consumer example when available.
   If given only a release artifact, use its metadata and the user's expected
   operation. Verify a supplied wheel directly without a checkout or rebuild.
   A supplied sdist contains the sources for its consumer build. Record the
   distribution name and version, its public import names, and the target
   interpreters and platforms. Map each import to its distribution. Trace
   the expected behavior to a concrete call, command, or file. If reviewing
   built artifacts, identify the exact filenames and digests before testing.
   [Distribution and import names](https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/)

   Establish trust before building, installing or running code. A virtual
   environment isolates Python packages, but [installation can execute code](https://pip.pypa.io/en/stable/topics/secure-installs/).
   Inspect unfamiliar archives and their declared dependencies as data first.
   Run untrusted builds and consumer checks only in a disposable sandbox with
   no credentials or access to private files and with restricted networking.
   Without that isolation, report archive findings and leave execution unverified.

2. **Build or inspect the requested distribution.** For a source change, use
   the project's build command and a fresh output directory. Build from a
   disposable source copy if the backend writes into the checkout during a
   review. Preserve any revision metadata the backend uses. Inspect the
   backend configuration and the files inside the result. When a shipped
   source distribution (sdist) is in scope, build a wheel from that archive in
   a clean build environment. This exposes inputs present only in the checkout.
   For example, plain `uv build` already builds the wheel from the sdist.
   Check the installed frontend and
   backend versions before choosing commands. [uv build behavior](https://docs.astral.sh/uv/concepts/projects/build/#using-uv-build)

3. **Check the installed dependency contract.** Read the wheel's
   `.dist-info/METADATA`. Compare its version, `Requires-Python`, runtime
   requirements, applicable markers, and advertised extras with the intended
   consumer contract. Include metadata computed by the backend. Create a fresh
   virtual environment for the selected interpreter and install the exact
   artifact by path, letting the installer resolve its declared dependencies.
   Start with the base installation. Test a promised extra in a separate clean
   environment so it cannot hide a missing base requirement. If a consumer
   uses a lock or constraints, verify that installation as such. Record what
   resolved and which dependency source was available. A development
   environment can supply undeclared dependencies. [Core metadata](https://packaging.python.org/en/latest/specifications/core-metadata/)

4. **Exercise the installed consumer.** Work in an empty directory outside the
   source tree. Use the environment's interpreter and launcher, without
   editable installs, source-path overrides, or inherited test fixtures. Check
   the imported package's origin if the source is ambiguous. Follow only the
   promises identified in step 1.

   - For a library, call its documented public import with a representative
     input and assert the result. For a bundled resource, exercise the feature
     that opens it and check the contents or their effect. Inspect resource
     lookup using the target Python's API. [Python 3.14 package resources](https://docs.python.org/3.14/library/importlib.resources.html)
   - For a command, invoke its installed entry point and check the promised
     output, exit status, or file. Exercise an advertised plugin or extra
     through the consumer that loads it.
   - For a typed public API, run a small downstream example with the project's
     supported checker against the installed package. Check that a valid call
     passes and an invalid one produces the expected diagnostic, or assert
     the inferred type. Check for a silent fallback to `Any` and inspect the
     packaged typing marker or stubs. [Distributing type information](https://typing.python.org/en/latest/spec/distributing.html)
   - For binary extensions, run the import and call on each target the
     verification needs to cover.

5. **Localize failures and report the evidence.** Follow a missing module,
   resource, launcher, or dependency back through the installed environment,
   wheel, and, where applicable, the sdist. For a repair, change the relevant
   metadata, package selection, or build input. Rebuild into a fresh output
   directory, install into a new environment, and repeat the failing consumer
   action. Report artifact identity, interpreter/platform, install mode,
   command and result. If a required runtime, build dependency, or artifact
   is unavailable, inspect what is present and name the blocked observation.
   Report a metadata-only review or locked-environment check at that scope.

## Example

A library's `load_defaults()` passes its checkout tests, but the installed
wheel raises `FileNotFoundError`. Call `load_defaults()` in the clean
environment and check one known value. Inspect the sdist and wheel for the
data file. If the sdist contains it and the wheel omits it, correct the wheel
backend's inclusion rule when a repair was requested. Repeat the same call on
the rebuilt installation. An import or a dependency consistency check alone
would leave this failure undetected.
