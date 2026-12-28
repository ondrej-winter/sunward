"""Read the selected settings from CLI overrides, the process and UTF-8 dotenv."""

import re
from typing import Any
lazy from pathlib import Path

import httpx
from pydantic import AliasChoices, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from sunward.features.runtime_configuration.application.exceptions import ConfigurationError
from sunward.features.runtime_configuration.application.hostname import is_hosted_hostname
lazy from sunward.features.runtime_configuration.application.dtos.app_settings import PrefetchRoute

ALIASES = {
    "diagnostics_enabled": "SUNWARD_DIAGNOSTICS",
    "prefetch_route": "SUNWARD_PREFETCH_ROUTE",
    "open_meteo_base_url": "OPEN_METEO_BASE_URL",
    "hosted_hostname": "SUNWARD_HOST",
    "cache": "SUNWARD_CACHE_DIR",
    "assets": "SUNWARD_ASSETS_DIR",
    "port": "SUNWARD_PORT",
}
_FILE_ERROR = "Cannot read .env. Check file permissions and UTF-8 encoding."
_ARCHIVE_ERROR = "Set OPEN_METEO_BASE_URL to an HTTP(S) base URL."
_HOST_ERROR = "Set SUNWARD_HOST to the lowercase public DNS name without scheme, path or port."


def _names(field: str) -> AliasChoices:
    return AliasChoices(ALIASES[field], field)


class EnvSettings(BaseSettings):
    """External values only. Absent entries leave the application defaults in effect."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        dotenv_filtering="only_existing",
        hide_input_in_errors=True,
    )

    diagnostics_enabled: bool | None = Field(None, validation_alias=_names("diagnostics_enabled"))
    prefetch_route: PrefetchRoute | None = Field(None, validation_alias=_names("prefetch_route"))
    open_meteo_base_url: str | None = Field(None, validation_alias=_names("open_meteo_base_url"), repr=False)
    hosted_hostname: str | None = Field(None, validation_alias=_names("hosted_hostname"), repr=False)
    cache: Path | None = Field(None, validation_alias=_names("cache"), repr=False)
    assets: Path | None = Field(None, validation_alias=_names("assets"), repr=False)
    port: int | None = Field(None, validation_alias=_names("port"), ge=1, le=65535)

    @field_validator("diagnostics_enabled", mode="before")
    @classmethod
    def opt_in(cls, value: object) -> object:
        """Enable summaries only on explicit opt-in."""
        return value == "1" if isinstance(value, str) else value

    @field_validator("*", mode="before")
    @classmethod
    def normalize(cls, value: object) -> object:
        """Reject selected blank values before path or boolean conversion."""
        if isinstance(value, str):
            value = value.strip()
            if not value or "\x00" in value:
                msg = "Expected nonempty text."
                raise ValueError(msg)
        return value

    @field_validator("hosted_hostname")
    @classmethod
    def public_host(cls, value: str | None) -> str | None:
        """Use the browser origin guard's DNS rules."""
        if value is not None and not is_hosted_hostname(value):
            msg = "Expected a lowercase DNS name."
            raise ValueError(msg)
        return value

    @field_validator("open_meteo_base_url")
    @classmethod
    def archive_origin(cls, value: str | None) -> str | None:
        """Accept only a bare HTTP(S) origin with an optional trailing slash."""
        if value is None:
            return None
        msg = "Expected an HTTP(S) origin."
        # Check before HTTPX normalizes away paths like /name/..
        if not re.fullmatch(r"https?://[^/@?#%\\\s]+/?", value, re.IGNORECASE) or value.removesuffix("/").endswith(":"):
            raise ValueError(msg)
        try:
            url = httpx.URL(value)
        except httpx.InvalidURL:
            raise ValueError(msg) from None
        if not url.host or (url.port is not None and not 1 <= url.port <= 65535):  # noqa: PLR2004
            raise ValueError(msg)
        return value


def load_settings_from_env(fields: tuple[str, ...], overrides: dict[str, object]) -> EnvSettings:
    """Mask unused fields before validation so unrelated settings cannot block a command."""
    selected = set(fields) if fields else set(ALIASES)
    # Init values outrank both environment sources. None suppresses an unused field.
    inputs: dict[str, Any] = {
        alias: overrides.get(name)
        for name, alias in ALIASES.items()
        if name not in selected or overrides.get(name) is not None
    }
    try:
        settings = EnvSettings(**inputs)
    except ValidationError as exc:
        key = str(exc.errors(include_input=False, include_context=False)[0]["loc"][0])
        msg = f"Invalid {key}. Check the supplied value."
        raise ConfigurationError(msg) from None
    except OSError, UnicodeDecodeError:
        raise ConfigurationError(_FILE_ERROR) from None
    if "open_meteo_base_url" in fields and settings.open_meteo_base_url is None:
        raise ConfigurationError(_ARCHIVE_ERROR)
    if "hosted_hostname" in fields and settings.hosted_hostname is None:
        raise ConfigurationError(_HOST_ERROR)
    return settings
