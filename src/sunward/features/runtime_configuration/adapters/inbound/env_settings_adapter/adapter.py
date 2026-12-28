"""Map validated environment values onto application defaults."""

from dataclasses import replace

from sunward.features.runtime_configuration.adapters.inbound.env_settings_adapter.settings import load_settings_from_env
from sunward.features.runtime_configuration.application.dtos import AppSettings


class EnvSettingsAdapter:
    """Read one immutable settings snapshot for the selected operation."""

    def load(self, *fields: str, defaults: AppSettings | None = None, **overrides: object) -> AppSettings:
        """Read all optional values, or just the fields requested by a launcher.

        Selecting the archive origin or hosted hostname makes it required.
        """
        settings = load_settings_from_env(fields, overrides)
        return replace(defaults or AppSettings(), **settings.model_dump(exclude_none=True))
