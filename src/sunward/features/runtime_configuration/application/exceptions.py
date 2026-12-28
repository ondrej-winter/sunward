"""Errors exposed to configuration consumers."""


class ConfigurationError(ValueError):
    """Report a settings failure without disclosing the supplied value."""
