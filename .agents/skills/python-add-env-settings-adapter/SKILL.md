---
name: python-add-env-settings-adapter
description: Add an environment-backed runtime settings adapter to a Python hexagonal vertical-slice app or library, using a configuration slice, application-owned settings DTOs, pydantic-settings adapter validation, and focused tests.
metadata:
  version: "1.4.0"
  last-verified: "2026-12-24T13:09:54Z"
---

# Add an Environment Settings Adapter

Use this skill when a Python hexagonal application or library needs runtime
configuration loaded from environment variables or a `.env` file.

This skill follows a concrete env settings adapter pattern:

- the owning configuration slice's application layer owns the runtime settings
  DTO and configuration exception,
- the owning configuration slice's inbound adapter owns `pydantic-settings`,
  environment aliases, parsing, and validation,
- the adapter entry point stays thin and maps validated adapter settings to the
  application DTO,
- tests isolate the process environment and `.env` lookup.

Resolve the linked assets from the installed skill directory, separately from
the target project. Use templates as starting points, then adapt fields, aliases,
defaults, validation rules, and package paths to the target project.

## Prerequisites

- The project follows a Python hexagonal vertical-slice layout with
  `src/<app_name>/features/` or a documented equivalent.
- Runtime configuration requirements are known well enough to identify required
  values, defaults, and validation rules.
- The project either already uses `pydantic-settings` or the user has approved
  adding it as a dependency.

## Target structure

```text
src/<app_name>/
└── features/
    └── runtime_configuration/
        ├── application/
        │   ├── dtos/
        │   │   ├── __init__.py
        │   │   └── app_settings.py
        │   └── exceptions.py
        └── adapters/
            └── inbound/
                └── env_settings_adapter/
                    ├── __init__.py
                    ├── adapter.py
                    └── settings.py

tests/unit/
└── features/
    └── runtime_configuration/
        ├── application/dtos/test_app_settings.py
        └── adapters/inbound/env_settings_adapter/test_env_settings.py

docs/
└── configuration.md

README.md
.env.example
```

Use `runtime_configuration` as the default slice name unless the project already
has a documented configuration slice. Adjust paths to match the repository's
existing test layout. Keep the same responsibilities and dependency direction.

## Steps

### 1. Define application-owned settings

Create or update
`src/<app_name>/features/runtime_configuration/application/dtos/app_settings.py`
from [app_settings.template.py](assets/app_settings.template.py).

The DTO should:

- represent runtime settings consumed by application services,
- use application-friendly types such as `Path`, `str`, `int`, `float`, `bool`,
  `Enum`, or `Literal`,
- keep application defaults in one canonical place,
- stay independent of `pydantic`, environment variables, and framework types.

If the project exposes DTOs from the configuration slice's
`application/dtos/__init__.py`, export `AppSettings` there following the local
pattern. Otherwise change the adapter and test imports to the concrete
`application.dtos.app_settings` module; the bundled templates assume the
package-level export. Inspect the actual package and existing configuration
before rendering; do not replace established settings or expose live values.

### 2. Add or reuse a configuration exception

If the project does not already have an application-level configuration error,
add one to
`src/<app_name>/features/runtime_configuration/application/exceptions.py` using
[exceptions.template.py](assets/exceptions.template.py) as a guide.

The adapter should translate `pydantic` validation failures into this exception
so callers do not depend on adapter library exception types.

### 3. Create the inbound adapter package

Create
`src/<app_name>/features/runtime_configuration/adapters/inbound/env_settings_adapter/`
with:

- `__init__.py` from [env_settings_adapter_init.template.py](assets/env_settings_adapter_init.template.py),
- `adapter.py` from [env_settings_adapter_adapter.template.py](assets/env_settings_adapter_adapter.template.py),
- `settings.py` from [env_settings_adapter_settings.template.py](assets/env_settings_adapter_settings.template.py).

Replace the example `example_app` package, `example app` display name,
`EXAMPLE_APP` environment prefix, aliases, defaults, and field names with
project-specific values.

### 4. Keep environment parsing in `settings.py`

`settings.py` is the external configuration boundary. It should own:

- environment variable alias constants,
- stable error-message constants,
- `.env` loading settings,
- string trimming and blank rejection,
- path normalization,
- feature-group validation when optional features require bundled settings,
- translation of `ValidationError` to the application `ConfigurationError`.

Use `SettingsConfigDict` with these defaults unless the project needs stricter
behavior:

```python
SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    case_sensitive=False,
    extra="ignore",
    hide_input_in_errors=True,
)
```

Keep `pydantic` and `pydantic-settings` imports inside the adapter package.

Verify source precedence against the installed dependency version. For this
template's `load()` path, process environment overrides `.env`, then application
defaults apply. Blank selected values fail validation rather than falling back.
Each field declares both the prefixed alias and its field name in an ordered
`AliasChoices`. The prefixed spelling wins within one source, and either
spelling in the process environment wins over either spelling in the file.
Keep name-based population disabled so both sources resolve to the same preferred
key before merging. Matching is case-insensitive. Document this accepted surface
before changing it. `.env` lookup and relative output paths use the process working directory;
converting a string to `Path` does not expand `~` or make it absolute.

Keep secrets out of both adapter-model and DTO representations. Suppressing
`repr` does not redact explicit serialization or field access; callers must not
log the whole settings object as a dictionary. Catch the application exception
type rather than parsing its human-readable message.

Translate dotenv read and UTF-8 decoding failures at the same boundary as
validation failures. Suppress the source exception when raising the safe
application error (`raise ConfigurationError(...) from None`). A chained
`ValidationError` can include configuration input in ordinary tracebacks.
`hide_input_in_errors` protects displayed validation messages, not `.errors()`,
exception context inspection or traceback tools that capture locals. Do not
serialize these diagnostics or settings values into logs. See the
[Pydantic configuration reference](https://docs.pydantic.dev/latest/api/config/#pydantic.config.ConfigDict.hide_input_in_errors)
and [Python exception chaining](https://docs.python.org/3/reference/simple_stmts.html#the-raise-statement).

### 5. Keep `adapter.py` thin

`adapter.py` should only convert validated `EnvSettings` into `AppSettings`.

Use `settings.model_dump()` when the adapter model contains all defaults that
should be passed through. Use `settings.model_dump(exclude_none=True)` when
optional adapter fields are `None` so application DTO defaults should apply.

Do not duplicate validation or add business logic in `adapter.py`.

### 6. Wire the adapter at the composition root

Update the CLI bootstrap, HTTP startup, worker startup, or other composition root
to:

1. instantiate `EnvSettingsAdapter`,
2. call `load()` once when starting the service or constructing the selected
   CLI command that requires configuration,
3. pass the resulting `AppSettings` into logging setup, service factories, and
   adapters that need runtime configuration.

Keep environment access centralized. CLI parsing, help, version, and any
configuration-free command must work without the required secret or dotenv file.
Exercise those paths in an empty working directory through every supported launcher.

### 7. Test DTO defaults and adapter behavior

Create or update tests from:

- [test_app_settings.template.py](assets/test_app_settings.template.py),
- [test_env_settings.template.py](assets/test_env_settings.template.py).

Adapter tests should use `monkeypatch` for environment variables and an autouse
fixture that changes into `tmp_path` so developer-local `.env` files cannot
affect test results.

Clear every supported alias and field-name environment spelling, including
case variants, before each test. Removing only the uppercase alias does not
isolate a case-insensitive boundary.

Cover at least:

- missing required settings raise `ConfigurationError`,
- blank text and blank path settings raise `ConfigurationError`,
- explicit values are trimmed and passed through,
- unset optional values use intended defaults,
- path-like values become `Path`,
- unrelated environment variables are ignored,
- environment precedence over `.env` for like and crossed alias/field spellings
  in both directions, including blank override rejection,
- secret exclusion from adapter and DTO representations,
- an existing dotenv file that cannot be read or decoded,
- sanitized configuration error tracebacks, including unrelated secret-bearing
  `.env` values when a required field is missing.

Choose override values that differ from their defaults. For a file read or
decoding failure, supply valid required values through the environment so
silently skipping the file would make the test fail.

### 8. Document every settings option

When adding or changing the settings model, create or update a canonical settings
reference under `docs/`, such as `docs/configuration.md`, using
[configuration.template.md](assets/configuration.template.md) as a starting point.

The settings reference should list every option exposed by `EnvSettings` and
include:

- environment variable name,
- application DTO field name when different,
- expected type or format,
- required/default behavior,
- safe example value,
- whether the value is secret and must be redacted,
- where the setting is used at runtime.

Keep this file synchronized with `settings.py`, `AppSettings`, and tests.

### 9. Maintain `.env.example`

Create or update the root `.env.example` from [env.example.template](assets/env.example.template).

The example file should list all supported environment variables, including
optional variables with defaults. Use safe placeholders for secret values and do
not include real credentials, tokens, private keys, or production URLs.

### 10. Reference configuration docs from the main README

Add or update a short configuration section in the main project documentation,
usually root `README.md`, using
[readme_configuration_section.template.md](assets/readme_configuration_section.template.md) as a guide.

The README section should point readers to the canonical settings reference and
the `.env.example` file rather than duplicating the full settings table.

If runtime configuration changes the user-facing surface, also update any
operator documentation with required environment variables, defaults, `.env`
support, and the `pydantic-settings` dependency.

Use `write-adr` if the configuration approach is a durable architectural
decision.

### 11. Validate locally

Run the settings DTO and environment adapter tests first. Then run the quality
gate required by the target project's `AGENTS.md` and executable task
definitions, using its configured lint, type, architecture, and test commands.
Report any unavailable checks and their limits.

## Design checklist

- Application code depends on `AppSettings`, not `BaseSettings`.
- The adapter owns environment aliases, parsing, validation, and `.env` support.
- Runtime defaults are intentional and defined in either the DTO or adapter model
  consistently.
- Validation errors are translated into an application exception.
- The composition root supplies one settings snapshot to the service or command
  that needs it.
- Tests isolate both environment variables and `.env` file lookup.
- `docs/configuration.md`, `.env.example`, README links, and settings tests stay
  synchronized with every `EnvSettings` field.

## Related skills

- Use `python-add-adapter` when the configuration boundary already exists and
  only an adapter implementation is needed.
- Use `update-project-docs` when runtime configuration changes require README or
  operator-facing documentation updates.
- Use `write-adr` when the configuration approach or boundary is a durable
  architectural decision.
