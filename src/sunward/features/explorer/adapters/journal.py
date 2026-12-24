"""Persist approvals and checkpoints separately from replaceable observations."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from sunward.features.climate.domain import IFS_START, Period, parse_date
from sunward.features.explorer.domain.calendar import last_day
from sunward.features.explorer.domain.downloads import Batch, Plan, Scope


@dataclass(frozen=True)
class Progress:
    """Count work in unique cell-days, including incomplete publications."""

    id: str = ""
    state: str = "idle"
    total: int = 0
    written: int = 0
    remaining: int = 0
    failed: int = 0
    queued: int = 0
    active: int = 0
    message: str = ""
    attempts: int = 0
    retries: int = 0


def _write(path: Path, payload: dict[str, object]) -> None:
    with NamedTemporaryFile("w", dir=path.parent, delete_on_close=False) as file:
        json.dump(payload, file, separators=(",", ":"), allow_nan=False)
        file.close()
        Path(file.name).replace(path)


def _period(pair: list[str]) -> Period:
    start, end = pair
    period = Period(parse_date(start), parse_date(end))
    if period.start < IFS_START or period.end > last_day():
        msg = "Recovery dates are outside the available IFS window."
        raise ValueError(msg)
    return period


def _validate(progress: Progress, plan: Plan) -> None:
    counts = (
        progress.total,
        progress.written,
        progress.remaining,
        progress.failed,
        progress.queued,
        progress.active,
        progress.attempts,
        progress.retries,
        plan.cached,
        plan.missing,
    )
    if any(type(n) is not int or n < 0 for n in counts) or (
        progress.written + progress.remaining != progress.total
        or progress.total != plan.missing
        or progress.retries > progress.attempts
        or (progress.state == "complete" and progress.remaining)
    ):
        msg = "Inconsistent download progress."
        raise ValueError(msg)
    plan.validate_approval()


class JournalChangedError(ValueError):
    """Another writer replaced this explorer's last checkpoint."""


class Journal:
    """Keep immutable scope separate so each batch checkpoint stays small."""

    def __init__(self, root: Path) -> None:
        self.directory = root / ".explorer-job"
        self.state = self.directory / "progress.json"
        self.plan = self.directory / "approval.json"
        self._observed: bytes | None = None

    def _checkpoint(self) -> bytes | None:
        try:
            return self.state.read_bytes()
        except FileNotFoundError:
            return None

    def _check_current(self) -> None:
        # All cooperating writers hold the dataset lock from this check through replacement.
        if self._checkpoint() != self._observed:
            msg = "Download progress changed in another explorer. Restart to read the current job."
            raise JournalChangedError(msg)

    def begin(self, plan: Plan, progress: Progress) -> None:
        """Under the dataset lock, reject stale ownership before replacing the approval."""
        self._check_current()
        self.directory.mkdir(exist_ok=True)
        scope = asdict(plan.scope)
        scope["periods"] = [(p.start.isoformat(), p.end.isoformat()) for p in plan.scope.periods]
        batches = [(b.cells, (b.period.start.isoformat(), b.period.end.isoformat())) for b in plan.batches]
        _write(
            self.plan,
            {
                "version": 1,
                "id": progress.id,
                "scope": scope,
                "cached": plan.cached,
                "missing": plan.missing,
                "batches": batches,
            },
        )
        self.save(progress)

    def save(self, progress: Progress) -> None:
        """Replace progress under the same lock as begin, after any pending publication."""
        _write(self.state, asdict(progress))
        self._observed = self.state.read_bytes()

    def clear(self) -> None:
        """Forget only the checkpoint this explorer observed, under the dataset lock."""
        self._check_current()
        self.state.unlink(missing_ok=True)
        self._observed = None
        self.plan.unlink(missing_ok=True)

    def load(self) -> tuple[Progress, Plan] | None:
        """Reject unknown formats and torn job identities before resumption."""
        self._observed = self._checkpoint()
        if self._observed is None:
            return None
        progress = Progress(**json.loads(self._observed))
        payload = json.loads(self.plan.read_text())
        if progress.state not in {"queued", "active", "paused", "failed", "complete"}:
            msg = "Unrecognized recovery state."
            raise ValueError(msg)
        if (
            payload["version"] != 1
            or not isinstance(progress.id, str)
            or not progress.id
            or payload["id"] != progress.id
        ):
            msg = "Incompatible or incomplete download journal."
            raise ValueError(msg)
        settings = payload["scope"]
        identity = ("dataset", "source", "revision", "grid", "model")
        if not isinstance(settings, dict) or not all(isinstance(settings.get(field), str) for field in identity):
            msg = "Missing download source identity."
            raise ValueError(msg)
        settings["cells"] = tuple(settings["cells"])
        settings["periods"] = tuple(_period(pair) for pair in settings["periods"])
        scope = Scope(**settings)
        batches = tuple(Batch(tuple(cells), _period(pair)) for cells, pair in payload["batches"])
        plan = Plan(scope, payload["cached"], payload["missing"], batches)
        _validate(progress, plan)
        return progress, plan
