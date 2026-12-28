"""Shared DNS rule for hosted configuration and browser access."""

import re


def is_hosted_hostname(host: str) -> bool:
    """Match the lowercase DNS name used for HTTPS origin checks."""
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    return len(host) <= 253 and re.fullmatch(rf"{label}(?:\.{label})+", host) is not None  # noqa: PLR2004
