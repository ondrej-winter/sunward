"""Restrict each explorer to one browser origin."""

from __future__ import annotations

import re
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING

from fastapi import Response

from sunward.features.runtime_configuration.application.hostname import is_hosted_hostname

if TYPE_CHECKING:
    from fastapi import Request


@dataclass(frozen=True)
class BrowserAccess:
    """Allow a loopback launcher or a hosted HTTPS origin."""

    origin: str

    def __post_init__(self) -> None:
        if re.fullmatch(r"http://127\.0\.0\.1(:[0-9]+)?", self.origin):
            return
        if not self.origin.startswith("https://") or not is_hosted_hostname(self.origin.removeprefix("https://")):
            msg = "Set SUNWARD_HOST to the lowercase public DNS name without scheme, path or port."
            raise ValueError(msg)

    def rejection(self, request: Request) -> Response | None:
        """Check the preserved Host and browser write origin."""
        if request.headers.getlist("host") != [self.origin.split("://", 1)[1]] or (
            request.method not in {"GET", "HEAD"} and request.headers.getlist("origin") != [self.origin]
        ):
            return Response(status_code=HTTPStatus.FORBIDDEN)
        return None
