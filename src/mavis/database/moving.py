"""Moves the database and log out of the project, where version 0.2.0 kept them."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from filecmp import cmp
from pathlib import Path

from mavis.config import Settings
from mavis.database.lock import only_user_of
from mavis.errors import StartupError

MOVE_COMMAND = "uv run mavis --move-data"


def refuse_to_start_without(settings: Settings) -> None:
    """Stop Mavis from starting without data that is still waiting to be moved.

    Raises:
        StartupError: There is an old database. Ignoring it would look like losing it.
    """
    old = settings.old_database_path
    if not settings.uses_private_folder or not old.is_file():
        return
    if settings.database_path.exists():
        raise StartupError(
            f"There are two databases: {settings.database_path} and an older one, {old}. "
            f"To finish moving the older one, or to see how to choose, run: {MOVE_COMMAND}"
        )
    raise StartupError(f"Your memories are still in {old}. To move them, run: {MOVE_COMMAND}")


def move_private_data(settings: Settings, named: Path | None = None) -> str:
    """Move an old database and log to the private folder, and return what was done.

    Nothing is ever replaced, and the old file goes only once its copy has been checked. Running
    it again after an interruption finishes the job.

    Args:
        settings: Where the files belong now.
        named: The old database, if it is not in the project's ``data`` folder.

    Raises:
        StartupError: Mavis is running, or the move needs a decision. Nothing was lost.
    """
    if not settings.uses_private_folder:
        raise StartupError(
            f"DATABASE_PATH is set, so Mavis would go on using {settings.database_path}. "
            "Delete that line from .env, then run this again."
        )
    new = settings.database_path.resolve()
    old = (named or settings.old_database_path).resolve()
    if old in (new, _unfinished(new)):
        raise StartupError(f"{old} is already in Mavis's folder, so it cannot be moved there.")
    if not old.is_file():
        if named:
            raise StartupError(f"There is no database at {old}.")
        where = f"Your data is in {new}." if new.exists() else f"There is no database at {old}."
        return "\n".join([f"Nothing to move. {where}", *_move_logs(settings)])

    # Both stay locked until the old file has gone, so that no Mavis can still be using it.
    with only_user_of(new), only_user_of(old):
        try:
            if not _is_from_mavis(old):
                raise StartupError(f"{old} is not a Mavis database, so nothing was moved.")
            if not new.exists():
                _copy(old, new)
            elif not _same_contents(old, new):
                raise StartupError(
                    f"There are two different databases:\n  {old}\n  {new}\n"
                    "Nothing was changed. Mavis uses the second one. Rename or delete the one you "
                    "do not want, then run this again."
                )
        except (sqlite3.Error, OSError) as error:
            raise StartupError(f"Could not copy {old}, so it is still there: {error}") from error
        return "\n".join([f"Moved your data to {new}.", *_remove(old), *_move_logs(settings)])


def _unfinished(path: Path) -> Path:
    """Return the temporary name of a copy that is not complete yet."""
    return path.with_name(f"{path.name}.moving")


def _copy(old: Path, new: Path) -> None:
    """Copy a database under a temporary name, and give it its real name once it is complete."""
    unfinished = _unfinished(new)
    unfinished.unlink(missing_ok=True)
    # SQLite's own copy also includes a change that a crash left in a separate journal file.
    with closing(sqlite3.connect(old)) as source, closing(sqlite3.connect(unfinished)) as target:
        source.backup(target)
    if not _same_contents(old, unfinished):
        raise StartupError(f"The copy of {old} was not complete, so nothing was moved.")
    unfinished.rename(new)


def _is_from_mavis(path: Path) -> bool:
    with closing(sqlite3.connect(path)) as connection:
        found = connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'memories'")
        return found.fetchone() is not None


def _same_contents(first: Path, second: Path) -> bool:
    """Whether two databases are healthy and hold exactly the same."""
    with closing(sqlite3.connect(first)) as one, closing(sqlite3.connect(second)) as other:
        return _read_all(one) == _read_all(other)


def _read_all(connection: sqlite3.Connection) -> list[object]:
    """Return everything in a database, value by value.

    SQLite's text dump would be shorter, but it leaves out whatever follows a zero character.
    """
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise sqlite3.DatabaseError("the database is damaged")
    tables = connection.execute(
        "SELECT type, name, sql FROM sqlite_master ORDER BY name"
    ).fetchall()
    rows = [
        connection.execute(f'SELECT * FROM "{name}"').fetchall()
        for kind, name, _ in tables
        if kind == "table"
    ]
    return [connection.execute("PRAGMA user_version").fetchone(), tables, rows]


def _remove(old: Path) -> list[str]:
    # The empty lock file stays, because deleting a lock would let two programs hold one each.
    try:
        old.unlink()
    except OSError as error:
        return [f"The old copy is still there, so delete it yourself: {old} ({error.strerror})."]
    return []


def _move_logs(settings: Settings) -> list[str]:
    """Move old log files, leaving any whose name is already taken."""
    problems = []
    for old in sorted(settings.old_log_folder.glob("mavis.log*")):
        new = settings.log_path.parent / old.name
        try:
            if new.exists():
                if not cmp(old, new, shallow=False):
                    problems.append(
                        f"There is already a newer log, so the old one was left at {old}."
                    )
                    continue
            else:
                new.parent.mkdir(parents=True, exist_ok=True)
                # Renamed at the end, so an interrupted copy is never mistaken for a whole one.
                shutil.copy2(old, _unfinished(new)).rename(new)
            old.unlink()
        except OSError as error:
            problems.append(f"This log could not be moved: {old} ({error.strerror}).")
    return problems
