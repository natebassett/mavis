"""Moves the database and log out of the project, where version 0.2.0 kept them."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from mavis.config import Settings
from mavis.database.lock import lock_file_for, only_user_of
from mavis.errors import StartupError

MOVE_COMMAND = "uv run mavis --move-data"


def refuse_to_start_without(settings: Settings) -> None:
    """Stop Mavis from starting empty while its data is still waiting to be moved.

    Raises:
        StartupError: There is only an old database. Starting now would look like losing it.
    """
    old = settings.old_database_path
    if settings.uses_private_folder and old.is_file() and not settings.database_path.exists():
        raise StartupError(f"Your memories are still in {old}. To move them, run: {MOVE_COMMAND}")


def move_private_data(settings: Settings, old: Path | None = None) -> str:
    """Move an old database and log to the private folder, and return what was done.

    Nothing is ever replaced, and the old file goes only once its copy has been checked. Running
    it again after an interruption finishes the job.

    Args:
        settings: Where the files belong now.
        old: The old database, if it is not in the project's ``data`` folder.

    Raises:
        StartupError: Mavis is running, or the move needs a decision. Nothing was lost.
    """
    if not settings.uses_private_folder:
        raise StartupError(
            f"DATABASE_PATH is set, so Mavis would go on using {settings.database_path}. "
            "Delete that line from .env, then run this again."
        )
    old, new = (old or settings.old_database_path).resolve(), settings.database_path.resolve()
    if old == new:
        raise StartupError(f"{new} is already in the right place.")
    if not old.is_file():
        where = f"Your data is in {new}." if new.exists() else f"There is no database at {old}."
        return "\n".join([f"Nothing to move. {where}", *_move_logs(settings)])

    with only_user_of(new), only_user_of(old):
        try:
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


def _copy(old: Path, new: Path) -> None:
    """Copy a database under a temporary name, and give it its real name once it is complete."""
    unfinished = new.with_name(f"{new.name}.moving")
    unfinished.unlink(missing_ok=True)
    # SQLite's own copy also includes a change that a crash left in a separate journal file.
    with closing(sqlite3.connect(old)) as source, closing(sqlite3.connect(unfinished)) as target:
        source.backup(target)
    if not _same_contents(old, unfinished):
        raise StartupError(f"The copy of {old} was not complete, so nothing was moved.")
    unfinished.rename(new)


def _same_contents(first: Path, second: Path) -> bool:
    """Whether two databases are healthy and hold exactly the same."""
    with closing(sqlite3.connect(first)) as one, closing(sqlite3.connect(second)) as other:
        healthy = all(
            connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            for connection in (one, other)
        )
        return healthy and list(one.iterdump()) == list(other.iterdump())


def _remove(old: Path) -> list[str]:
    try:
        old.unlink()
        lock_file_for(old).unlink(missing_ok=True)
        if not any(old.parent.iterdir()):
            old.parent.rmdir()
    except OSError as error:
        return [f"The old copy is still there, so delete it yourself: {old} ({error.strerror})."]
    return []


def _move_logs(settings: Settings) -> list[str]:
    """Move old log files, leaving any whose name is already taken."""
    kept = []
    new_folder = settings.log_path.parent
    for log in sorted(settings.old_log_folder.glob("mavis.log*")):
        if (new_folder / log.name).exists():
            kept.append(f"There is already a newer log, so the old one was left at {log}.")
            continue
        try:
            new_folder.mkdir(parents=True, exist_ok=True)
            shutil.move(log, new_folder / log.name)
        except OSError as error:
            kept.append(f"This log could not be moved: {log} ({error.strerror}).")
    return kept
