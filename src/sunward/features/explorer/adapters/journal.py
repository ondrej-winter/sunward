"""Persist approvals and checkpoints separately from replaceable observations."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from sunward.features.climate.domain import IFS_START, Period, parse_date
from sunward.features.climate.grid import IfsCell
from sunward.features.explorer.adapters.gaps import Batch, Plan, Scope
from sunward.features.explorer.domain.calendar import last_day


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
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        json.dump(payload, file, separators=(",", ":"), allow_nan=False)
    temporary.replace(path)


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
    cells = set(plan.scope.cells)
    for key in cells:
        IfsCell.from_id(key)
    days = {day for period in plan.scope.periods for day in period.dates()}
    if (
        not plan.missing
        or plan.cached + plan.missing != len(cells) * len(days)
        or sum(batch.days for batch in plan.batches) != plan.missing
        or any(not cells.issuperset(batch.cells) or not days.issuperset(batch.period.dates()) for batch in plan.batches)
    ):
        msg = "Inconsistent download scope."
        raise ValueError(msg)


class Journal:
    """Keep immutable scope separate so each batch checkpoint stays small."""

    def __init__(self, root: Path) -> None:
        self.directory = root / ".explorer-job"
        self.state = self.directory / "progress.json"
        self.plan = self.directory / "approval.json"

    def begin(self, plan: Plan, progress: Progress) -> None:
        """Persist the original authorization before the first request."""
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
        """Replace a checkpoint only after publishing validated observations."""
        _write(self.state, asdict(progress))

    def clear(self) -> None:
        """Remove recovery only."""
        self.state.unlink(missing_ok=True)
        self.plan.unlink(missing_ok=True)

    def load(self) -> tuple[Progress, Plan] | None:
        """Reject unknown formats and torn job identities before resumption."""
        if not self.state.exists():
            return None
        progress = Progress(**json.loads(self.state.read_text()))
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
