"""Immutable application settings and defaults for a single launch."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Self

from sunward.features.runtime_configuration.application.exceptions import ConfigurationError

LOOPBACK = "127.0.0.1"
DATA_ROOT = Path("/data")
CATALOGUE_DIR_NAME = "catalogue-europe"
type PrefetchRoute = Literal["public", "internal"]


@dataclass(frozen=True, slots=True, kw_only=True)
class AppSettings:
    """Runtime inputs for commands and both explorer launchers."""

    diagnostics_enabled: bool = False
    prefetch_route: PrefetchRoute = "public"
    open_meteo_base_url: str | None = field(default=None, repr=False)
    hosted_hostname: str | None = field(default=None, repr=False)
    cache: Path = field(default=Path(".sunward-cache"), repr=False)
    assets: Path = field(default=Path("web/dist"), repr=False)
    port: int = 8765

    @classmethod
    def hosted(cls) -> Self:
        """Start the hosted explorer with persistent storage."""
        return cls(cache=DATA_ROOT / "cache")

    @property
    def geonames_dir(self) -> Path:
        """Location of the compiled European catalogue and its source files."""
        return self.cache / CATALOGUE_DIR_NAME

    def require_archive_url(self) -> str:
        """Return the configured archive origin for network commands."""
        if self.open_meteo_base_url is None:
            msg = "An archive URL is required."
            raise ConfigurationError(msg)
        return self.open_meteo_base_url

    @property
    def origin(self) -> str:
        """Return the sole accepted local browser origin."""
        return f"http://{LOOPBACK}" if self.port == 80 else f"http://{LOOPBACK}:{self.port}"  # noqa: PLR2004
