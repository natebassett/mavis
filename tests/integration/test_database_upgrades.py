"""An older database is upgraded completely or not at all, after a backup."""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from mavis.actions import AuditTrail
from mavis.app import create_orchestrator
from mavis.capabilities import Requester, Source
from mavis.config import Settings
from mavis.database import (
    Database,
    DatabaseInUseError,
    DatabaseUpgradeError,
    backup_path_for,
    only_user_of,
    schema,
)
from mavis.memory import MemoryStore, PreferenceStore
from tests.support.old_database import contents, make_old_database, version_of

OWNER = "mavis-owner"
TABLES = ("memories", "preferences", "action_events")


@pytest.fixture
def old(tmp_path):
    path = tmp_path / "mavis.sqlite3"
    make_old_database(path)
    return path


def everything(path):
    return {table: contents(path, table) for table in TABLES}


def test_nothing_in_a_version_0_2_0_database_is_lost(old):
    before = everything(old)
    assert all(before.values())

    database = Database(old)

    assert version_of(old) == len(schema.UPGRADES)
    after = everything(old)
    for table in TABLES:
        for row_before, row_after in zip(before[table], after[table], strict=True):
            shared = row_before.keys() & row_after.keys()
            assert {k: row_before[k] for k in shared} == {k: row_after[k] for k in shared}
            # Preferences are now known by whose they are and their key, not by a number.
            assert ("preference_key" if table == "preferences" else "id") in shared
    assert [memory.id for memory in MemoryStore(database).all(OWNER)] == [4, 5, 3, 1]
    assert {row["source"] for row in after["memories"]} == {"unknown"}
    # "voice" is no longer a preference, so it is kept for the owner but never read.
    [voice] = after["preferences"]
    assert (voice["member_id"], voice["preference_value"]) == (OWNER, "calm")
    with pytest.raises(ValueError):
        PreferenceStore(database).get(OWNER, "voice")
    last = AuditTrail(database).events_for("request-1")[-1]
    assert last.message == "Turned on the Kitchen Main Light."
    assert last.source is Source.UNKNOWN


def test_the_backup_is_the_old_database(old):
    before = everything(old)

    Database(old)

    backup = backup_path_for(old)
    assert version_of(backup) == 0
    assert everything(backup) == before


def test_a_new_database_needs_no_backup(tmp_path):
    path = tmp_path / "mavis.sqlite3"
    Database(path)

    assert version_of(path) == len(schema.UPGRADES)
    assert [file.name for file in tmp_path.iterdir()] == ["mavis.sqlite3"]


def test_opening_an_upgraded_database_again_changes_nothing(old):
    Database(old)
    backup_path_for(old).unlink()
    before = old.read_bytes()

    Database(old)

    assert old.read_bytes() == before
    assert not backup_path_for(old).exists()


def test_a_failure_halfway_changes_nothing_and_the_next_start_tries_again(monkeypatch, old):
    before = everything(old)
    good = schema.UPGRADES
    broken = (*good, ("CREATE TABLE extra (id)", "DELETE FROM memories", "NOT SQL"))
    monkeypatch.setattr(schema, "UPGRADES", broken)

    with pytest.raises(DatabaseUpgradeError, match="left as it was"):
        Database(old)

    assert version_of(old) == 0
    assert everything(old) == before

    monkeypatch.setattr(schema, "UPGRADES", good)
    assert len(MemoryStore(Database(old)).all(OWNER)) == len(before["memories"])


def test_a_failed_backup_stops_the_upgrade(monkeypatch, old):
    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("mavis.database.upgrades.back_up", fail)

    with pytest.raises(DatabaseUpgradeError, match="disk full"):
        Database(old)

    assert version_of(old) == 0


def test_a_newer_database_is_refused_untouched(monkeypatch, old):
    Database(old)
    before = old.read_bytes()
    monkeypatch.setattr(schema, "UPGRADES", ())

    with pytest.raises(DatabaseUpgradeError, match="newer version"):
        Database(old)

    assert old.read_bytes() == before


def test_a_file_that_is_not_a_database_is_refused_untouched(tmp_path):
    path = tmp_path / "mavis.sqlite3"
    path.write_bytes(b"not a database" * 100)

    with pytest.raises(DatabaseUpgradeError):
        Database(path)

    assert path.read_bytes() == b"not a database" * 100


def test_a_second_mavis_stops_before_the_backup_and_the_upgrade(old):
    with only_user_of(old), pytest.raises(DatabaseInUseError), only_user_of(old):
        Database(old)

    assert version_of(old) == 0
    assert not backup_path_for(old).exists()


def test_an_error_undoes_every_change_made_with_it(tmp_path):
    database = Database(tmp_path / "mavis.sqlite3")
    store = MemoryStore(database)
    store.add(OWNER, "I like tea")

    with pytest.raises(RuntimeError), database.connect() as connection:
        connection.execute("DELETE FROM memories")
        connection.execute("CREATE TABLE extra (id)")
        raise RuntimeError

    assert [memory.content for memory in store.all(OWNER)] == ["I like tea"]
    with database.connect() as connection:
        assert not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'extra'").fetchone()


@pytest.mark.parametrize(("age", "is_kept"), [(6.9, True), (7, False)])
def test_the_backup_is_deleted_after_seven_days(old, age, is_kept):
    database, backup = Database(old), backup_path_for(old)
    made = datetime(2026, 12, 1, tzinfo=UTC)
    os.utime(backup, (made.timestamp(), made.timestamp()))

    database.tidy(made + timedelta(days=age))

    assert backup.exists() is is_kept


def test_a_backup_that_cannot_be_deleted_is_reported(monkeypatch, old, tmp_path):
    Database(old)
    os.utime(backup_path_for(old), (0, 0))
    monkeypatch.setattr("mavis.database.connection.delete_backup", lambda path: False)
    log = tmp_path / "mavis.log"
    log.touch()

    mavis = create_orchestrator(Settings("INFO", log, old))

    report = mavis.process("status", Requester("mavis-owner", "typed", 1.0))
    assert "Problems with: Backup." in report
    assert str(backup_path_for(old)) in report


def test_a_negative_database_version_is_refused_untouched(old):
    with closing(sqlite3.connect(old)) as connection, connection:
        connection.execute("PRAGMA user_version = -1")
    before = old.read_bytes()

    with pytest.raises(DatabaseUpgradeError, match="invalid database version"):
        Database(old)

    assert old.read_bytes() == before
    assert not backup_path_for(old).exists()
