# Configuration

This document is the canonical reference for runtime configuration options.
Keep it synchronized with `EnvSettings`, `AppSettings`, `.env.example`, and
settings tests.

## Environment variables

| Variable                      | Field             | Required | Default                        | Example                        | Secret | Description                            |
| ----------------------------- | ----------------- | -------- | ------------------------------ | ------------------------------ | ------ | -------------------------------------- |
| `EXAMPLE_APP_REQUIRED_SECRET` | `required_secret` | Yes      | None                           | `change-me-local-secret`       | Yes    | Shared secret used by the application. |
| `EXAMPLE_APP_SERVICE_URL`     | `service_url`     | No       | `https://service.example.test` | `https://service.example.test` | No     | Base URL for the external service.     |
| `EXAMPLE_APP_OUTPUT_PATH`     | `output_path`     | No       | `.local-data/output.sqlite3`   | `.local-data/output.sqlite3`   | No     | Local path for runtime output data.    |

## Notes

- The optional `.env` file uses UTF-8. A file read or decoding failure raises
  the application's configuration error.
- Process environment overrides `.env`, then declared defaults apply. Names are
  case-insensitive. Either supported process spelling overrides either file
  spelling. Within one source, the prefixed variable takes priority over the field name.
  Unknown keys are ignored; selected blank text or path values are rejected.
- `.env` is read from the working directory. Relative output paths remain
  relative to that directory; `~` is not expanded automatically.
- The service or selected command loads its settings once when it needs them.
  CLI help, version, and configuration-free commands work without these values.
  Each explicit `load()` reads a fresh snapshot; existing DTOs do not update.
- Secret values must not be committed, logged, printed, or included in error
  messages.
- Secret fields are excluded from object representations; explicit dictionary
  serialization and direct access still contain the secret and must not be logged.
- Configuration errors suppress input-bearing validation chains. Explicit error
  serialization, exception context inspection and traceback-local capture may
  still expose values; do not log them.
- Use `.env.example` as the starting point for local configuration.
