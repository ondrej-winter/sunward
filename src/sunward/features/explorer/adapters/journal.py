"""Persist approvals and checkpoints separately from replaceable observations."""

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from sunward.features.climate.domain import Period
from sunward.features.explorer.adapters.gaps import Batch, Plan, Scope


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
    return Period(date.fromisoformat(pair[0]), date.fromisoformat(pair[1]))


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
        if payload["version"] != 1 or payload["id"] != progress.id or payload["missing"] != progress.total:
            msg = "Incompatible or incomplete download journal."
            raise ValueError(msg)
        settings = payload["scope"]
        settings["cells"] = tuple(settings["cells"])
        settings["periods"] = tuple(_period(pair) for pair in settings["periods"])
        scope = Scope(**settings)
        batches = tuple(Batch(tuple(cells), _period(pair)) for cells, pair in payload["batches"])
        return progress, Plan(scope, payload["cached"], payload["missing"], batches)
