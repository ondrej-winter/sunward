"""Restrict each explorer to one browser origin and protect hosted data."""

from __future__ import annotations

import re
from base64 import b64encode
from dataclasses import dataclass, field
from http import HTTPStatus
from secrets import compare_digest
from typing import TYPE_CHECKING

from fastapi import Response

from sunward.features.runtime_configuration.application.hostname import is_hosted_hostname

if TYPE_CHECKING:
    from fastapi import Request


@dataclass(frozen=True)
class BrowserAccess:
    """Require credentials for every origin except the local launcher."""

    origin: str
    password: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.password is None and re.fullmatch(r"http://127\.0\.0\.1(:[0-9]+)?", self.origin):
            return
        if not self.origin.startswith("https://") or not is_hosted_hostname(self.origin.removeprefix("https://")):
            msg = "Set SUNWARD_HOST to the lowercase public DNS name without scheme, path or port."
            raise ValueError(msg)
        if not self.password or not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", self.password):
            msg = "Invalid Sunward password file. Restore it or generate a new one."
            raise ValueError(msg)

    def rejection(self, request: Request) -> Response | None:
        """Check the preserved Host, browser write origin and complete Basic credential."""
        if request.headers.getlist("host") != [self.origin.split("://", 1)[1]] or (
            request.method not in {"GET", "HEAD"} and request.headers.getlist("origin") != [self.origin]
        ):
            return Response(status_code=HTTPStatus.FORBIDDEN)
        if self.password is None:
            return None
        scheme, _, value = request.headers.get("authorization", "").partition(" ")
        expected = b64encode(f"sunward:{self.password}".encode())
        if scheme.lower() == "basic" and compare_digest(value.encode(), expected):
            return None
        return Response(
            status_code=HTTPStatus.UNAUTHORIZED,
            headers={"WWW-Authenticate": 'Basic realm="Sunward"', "Cache-Control": "no-store"},
        )
