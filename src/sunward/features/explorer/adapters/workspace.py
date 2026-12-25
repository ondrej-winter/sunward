"""Transactional, versioned personal storage kept outside the observation cache."""

import json
import re
import sqlite3
from collections.abc import Callable, Generator
from contextlib import closing, contextmanager
from pathlib import Path
from threading import RLock

from sunward.features.explorer.domain import DEFAULT_EXCLUSIONS

VERSION = 1


class Workspace:
    """Open short-lived connections so browser requests can run on separate threads."""

    def __init__(self, directory: Path, defaults: tuple[str, ...] = DEFAULT_EXCLUSIONS) -> None:
        self.defaults = defaults
        self.file = directory / "workspace.sqlite3"
        self.backup = directory / "workspace.before-v1.sqlite3"
        self._lock = RLock()

    @contextmanager
    def _open(self) -> Generator[sqlite3.Connection]:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            exists = self.file.is_file()
            with closing(sqlite3.connect(self.file)) as db, db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version > VERSION:
                    msg = "This workspace needs a newer Sunward version. Your data has been preserved."
                    raise ValueError(msg)
                if version < VERSION:
                    if exists and not self.backup.exists():
                        temporary = self.backup.with_suffix(".tmp")
                        with closing(sqlite3.connect(temporary)) as backup:
                            db.backup(backup)
                        temporary.replace(self.backup)
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                    db.execute(
                        "CREATE TABLE items(kind TEXT,id TEXT,label TEXT NOT NULL, "
                        "payload TEXT NOT NULL, PRIMARY KEY(kind,id))"
                    )
                    db.execute("PRAGMA user_version=1")
                yield db

    def exclusions(self) -> tuple[str, ...]:
        """Resolve fresh defaults without creating a database on first read."""
        if not self.file.exists():
            return self.defaults
        with self._open() as db:
            row = db.execute("SELECT value FROM preferences WHERE key='excluded'").fetchone()
        if row is None:
            return self.defaults
        codes = json.loads(row[0])
        if not isinstance(codes, list) or not all(
            isinstance(code, str) and re.fullmatch("[A-Z]{2}", code) for code in codes
        ):
            msg = "Invalid workspace exclusions. Save the country defaults again."
            raise ValueError(msg)
        return tuple(codes)

    def save_exclusions(self, countries: tuple[str, ...]) -> None:
        """Replace only the country preference."""
        with self._open() as db:
            db.execute("INSERT OR REPLACE INTO preferences VALUES('excluded',?)", [json.dumps(countries)])

    def items(self) -> list[dict[str, object]]:
        """Keep unsupported search versions listed without executing them."""
        if not self.file.exists():
            return []
        with self._open() as db:
            rows = db.execute("SELECT kind,id,label,payload FROM items ORDER BY label COLLATE NOCASE,id").fetchall()
        return [
            {"kind": kind, "id": key, "label": label, "payload": json.loads(payload)}
            for kind, key, label, payload in rows
        ]

    def put(
        self,
        kind: str,
        key: str,
        label: str,
        payload: dict[str, object],
        *,
        can_replace: Callable[[dict[str, object]], bool] | None = None,
    ) -> None:
        """Check the stored payload and replace the item in one write transaction.

        Raises:
            ValueError: The caller cannot edit the current version. The item stays intact.

        """
        with self._open() as db:
            if can_replace is not None:
                # The initial migration already owns a write transaction.
                if not db.in_transaction:
                    db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT payload FROM items WHERE kind=? AND id=?", [kind, key]).fetchone()
                if row is not None and not can_replace(json.loads(row[0])):
                    msg = "This saved item belongs to a different version."
                    raise ValueError(msg)
            db.execute(
                "INSERT OR REPLACE INTO items VALUES (?,?,?,?)",
                [kind, key, label, json.dumps(payload, allow_nan=False)],
            )

    def delete(self, kind: str, key: str) -> None:
        """Remove one specific saved item."""
        with self._open() as db:
            db.execute("DELETE FROM items WHERE kind=? AND id=?", [kind, key])
