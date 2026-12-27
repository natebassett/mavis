"""The copy of the database made just before an upgrade."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Long enough to notice a problem, without keeping old private data for longer than needed.
BACKUP_LIFETIME = timedelta(days=7)


def backup_path_for(database_path: Path) -> Path:
    """Return where the backup of a database goes."""
    return database_path.with_name(f"{database_path.name}.backup")


def back_up(connection: sqlite3.Connection, database_path: Path) -> None:
    """Copy the database and check the copy, replacing any earlier backup.

    Raises:
        sqlite3.Error: The copy failed, or is damaged.
    """
    backup = backup_path_for(database_path)
    unfinished = backup.with_name(f"{backup.name}.new")
    unfinished.unlink(missing_ok=True)
    with closing(sqlite3.connect(unfinished)) as copy:
        connection.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("the backup is damaged")
    unfinished.replace(backup)


def backup_is_overdue(database_path: Path, now: datetime) -> bool:
    """Whether a backup exists and should be gone by now."""
    try:
        made = datetime.fromtimestamp(backup_path_for(database_path).stat().st_mtime, UTC)
    except OSError:
        return False
    return now - made >= BACKUP_LIFETIME


def delete_backup(database_path: Path) -> bool:
    """Delete the backup, finished or not. Returns False if a file could not be deleted."""
    backup = backup_path_for(database_path)
    try:
        backup.unlink(missing_ok=True)
        backup.with_name(f"{backup.name}.new").unlink(missing_ok=True)
    except OSError:
        return False
    return True
