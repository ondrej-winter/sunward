"""Bind a user-visible estimate to an exact set of cell-days."""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING
from uuid import uuid4

from sunward.diagnostics import current
from sunward.features.explorer.adapters.gaps import preview

if TYPE_CHECKING:
    from sunward.features.explorer.adapters.study import DecemberStudy
    from sunward.features.explorer.application import Searches
    from sunward.features.explorer.domain.downloads import Plan


MAX_PENDING = 4


class Downloads:
    """Keep proposals ephemeral, scoped and single use."""

    def __init__(self, study: DecemberStudy, searches: Searches) -> None:
        self.study = study
        self.searches = searches
        self._lock = Lock()
        self._pending: dict[str, tuple[str, Plan]] = {}

    def prepare(self, result: str, town: str) -> dict[str, object]:
        """Resolve the actual candidate cells and independent reference on the server."""
        _, window, _ = self.searches.snapshot(result)
        scope = self.study.scope(window.groups, window, town)
        plan = preview(self.study.cache, scope)
        self.searches.snapshot(result)
        if event := current():
            event.cached = plan.cached
            event.missing = plan.missing
        token = uuid4().hex
        with self._lock:
            if len(self._pending) >= MAX_PENDING:
                self._pending.pop(next(iter(self._pending)))
            self._pending[token] = (result, plan)
        return plan.summary() | {"token": token, "eligible_for_automatic": plan.automatic()}

    def decline(self, token: str) -> None:
        """Invalidate a proposal without touching the cache."""
        with self._lock:
            self._pending.pop(token, None)

    def consume(self, token: str) -> Plan:
        """Require a fresh preview for an expired query or changed coverage."""
        with self._lock:
            item = self._pending.pop(token, None)
        if item is None:
            msg = "This preview expired. Check coverage again."
            raise ValueError(msg)
        key, plan = item
        self.searches.snapshot(key)
        if not plan.missing or preview(self.study.cache, plan.scope) != plan:
            msg = "Coverage changed. Check coverage again before downloading."
            raise ValueError(msg)
        return plan
