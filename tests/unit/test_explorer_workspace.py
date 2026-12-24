import sqlite3
from contextlib import closing

import pytest

from sunward.features.explorer.adapters.workspace import Workspace


def test_edit_and_remove_across_restarts(tmp_path) -> None:
    db = Workspace(tmp_path)
    assert db.items() == []
    db.save_exclusions(("FR",))
    db.put("search", "a", "A", {"version": 1, "dates": {"months": [1, 12]}})
    db.put("favourite", "3167777", "Sanremo", {})
    fresh = Workspace(tmp_path)
    assert fresh.exclusions() == ("FR",)
    assert {i["label"] for i in fresh.items()} == {"A", "Sanremo"}
    fresh.put("favourite", "3167777", "Home", {})
    fresh.put("search", "a", "Saved", {"version": 1})
    assert {i["label"] for i in db.items()} == {"Home", "Saved"}
    fresh.delete("search", "a")
    fresh.delete("favourite", "3167777")
    assert Workspace(tmp_path).items() == []


def test_migration_backup_and_future_workspace(tmp_path) -> None:
    db = Workspace(tmp_path)
    with closing(sqlite3.connect(db.file)) as conn, conn:
        conn.execute("CREATE TABLE preferences(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        conn.execute("INSERT INTO preferences VALUES('excluded','[]')")
    assert db.exclusions() == ()
    assert db.backup.exists()
    with closing(sqlite3.connect(db.file)) as conn, conn:
        conn.execute("PRAGMA user_version=99")
    before = db.file.read_bytes()
    with pytest.raises(ValueError, match="newer"):
        db.save_exclusions(("ES",))
    assert db.file.read_bytes() == before


def test_bad_upgrade_keeps_original(tmp_path) -> None:
    db = Workspace(tmp_path)
    with closing(sqlite3.connect(db.file)) as conn, conn:
        conn.execute("CREATE TABLE items(incompatible TEXT)")
    with pytest.raises(sqlite3.DatabaseError):
        db.items()
    with closing(sqlite3.connect(db.file)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='preferences'").fetchone() is None


@pytest.mark.parametrize("invalid", ["null", '"ES"', '["FR", null]', '["es"]'])
def test_bad_stored_exclusions_can_be_replaced(tmp_path, invalid) -> None:
    db = Workspace(tmp_path)
    db.save_exclusions(("FR",))
    with closing(sqlite3.connect(db.file)) as conn, conn:
        conn.execute("UPDATE preferences SET value=? WHERE key='excluded'", [invalid])
    with pytest.raises(ValueError, match="exclusions"):
        db.exclusions()
    db.save_exclusions(())
    assert db.exclusions() == ()


def test_saved_version_check_excludes_other_sqlite_writers(tmp_path) -> None:
    store = Workspace(tmp_path)
    store.put("search", "trip", "Future", {"version": 2})

    def supported(payload):
        with closing(sqlite3.connect(store.file, timeout=0)) as writer, pytest.raises(sqlite3.OperationalError) as err:
            writer.execute("BEGIN IMMEDIATE")
        assert err.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        return payload["version"] == 1

    with pytest.raises(ValueError, match="different version"):
        store.put("search", "trip", "Old", {"version": 1}, can_replace=supported)
    assert Workspace(tmp_path).items() == [
        {"kind": "search", "id": "trip", "label": "Future", "payload": {"version": 2}}
    ]
