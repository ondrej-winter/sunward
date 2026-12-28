"""Run one private Sunward instance behind a TLS-terminating reverse proxy."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from secrets import token_urlsafe
from typing import TYPE_CHECKING

import uvicorn

from sunward.adapters.inbound.web.access import BrowserAccess
from sunward.bootstrap.explorer import Settings, build_app
from sunward.features.explorer.adapters.europe import DATASET, build

if TYPE_CHECKING:
    from fastapi import FastAPI


def _password(file: Path) -> str:
    if not file.exists():
        with open(file, "x", encoding="ascii", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(token_urlsafe(32) + "\n")
    return file.read_text(encoding="ascii").strip()


def hosted_app(data: Path, host: str) -> FastAPI:
    """Initialise a persistent catalogue once and check it on subsequent starts."""
    access = BrowserAccess(f"https://{host}", _password(data / "password"))
    settings = Settings(cache=data / "cache", workspace=data / "workspace", dataset=DATASET)
    sys.stderr.write("Preparing the European town catalogue…\n")
    build(settings.cache, None, None)
    return build_app(settings, access=access)


if __name__ == "__main__":
    uvicorn.run(
        hosted_app(Path("/data"), os.environ["SUNWARD_HOST"]),
        host="0.0.0.0",  # noqa: S104 - internal container network only
        port=8765,
        proxy_headers=False,
        access_log=False,
    )
