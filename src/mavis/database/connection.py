"""The SQLite file that holds everything Mavis keeps."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from mavis.database.backup import backup_is_overdue, delete_backup
from mavis.database.upgrades import upgrade

logger = logging.getLogger(__name__)


class Database:
    """An up-to-date SQLite file holding the Mavis tables."""

    def __init__(self, path: Path) -> None:
        """Open the file, creating or upgrading it if needed.

        Raises:
            StartupError: It cannot be read or upgraded, or a newer Mavis made it.
        """
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        upgrade(self.path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection whose changes are all saved together, or not at all."""
        # Python's default mode does not cover every statement, so the transaction is explicit.
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.row_factory = sqlite3.Row
            # Overwrites what is deleted. Without it, the text stays readable in the file.
            connection.execute("PRAGMA secure_delete = ON")
            # Claiming the right to write now means that two threads wait for each other here,
            # not halfway through.
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            # After an error this is never reached, and closing undoes everything.
            connection.execute("COMMIT")

    @contextmanager
    def erasing(self) -> Iterator[sqlite3.Connection]:
        """Like ``connect``, for changes whose old text must not stay in any file.

        If a trace cannot be cleared now, ``has_traces`` says so and ``tidy`` tries again.
        """
        with self.connect() as connection:
            before = connection.total_changes
            yield connection
            if connection.total_changes > before:
                # Saved together with the change, so not even a crash forgets to finish.
                connection.execute("INSERT OR IGNORE INTO erasing (id) VALUES (1)")
        self._clear_traces()

    def has_traces(self) -> bool:
        """Whether some erased text may still be in the files."""
        with self.connect() as connection:
            return connection.execute("SELECT 1 FROM erasing").fetchone() is not None

    def tidy(self, now: datetime) -> None:
        """Delete an old backup, and finish clearing erased text if that failed before."""
        if self.has_overdue_backup(now) and not delete_backup(self.path):
            logger.warning("The backup from before the last upgrade could not be deleted.")
        self._clear_traces()

    def has_overdue_backup(self, now: datetime) -> bool:
        """Whether there is still a backup that should have been deleted."""
        return backup_is_overdue(self.path, now)

    def _clear_traces(self) -> None:
        """Remove erased text from the backup and from the unused parts of the file."""
        if not self.has_traces():
            return
        backup_is_gone = delete_backup(self.path)
        try:
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                # Otherwise the copy that VACUUM makes could be written to another file.
                connection.execute("PRAGMA temp_store = MEMORY")
                connection.execute("VACUUM")
                if backup_is_gone:
                    connection.execute("DELETE FROM erasing")
        except sqlite3.Error as error:
            logger.warning("Erased text could not be cleared: %s.", type(error).__name__)
