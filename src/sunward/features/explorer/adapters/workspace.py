"""Store personal preferences separately from disposable weather data."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS


class Workspace:
    """Open short-lived connections so browser requests can run on separate threads."""

    def __init__(self, directory: Path) -> None:
        self.file = directory / "workspace.sqlite3"

    def exclusions(self) -> tuple[str, ...]:
        """Resolve fresh defaults without creating a database on first read."""
        if not self.file.exists():
            return DEFAULT_EXCLUSIONS
        with closing(sqlite3.connect(self.file)) as db:
            row = db.execute("SELECT value FROM preferences WHERE key='excluded'").fetchone()
        return tuple(json.loads(row[0])) if row else DEFAULT_EXCLUSIONS

    def save_exclusions(self, countries: tuple[str, ...]) -> None:
        """Replace only the country preference."""
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("INSERT OR REPLACE INTO preferences VALUES('excluded',?)", [json.dumps(countries)])
