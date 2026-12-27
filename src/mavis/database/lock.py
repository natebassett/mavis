"""Lets only one running Mavis use a database at a time."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from mavis.errors import StartupError

try:
    import msvcrt

    def _lock(file: BinaryIO) -> None:
        """Claim the first byte, or raise OSError if another program has it."""
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

except ImportError:  # Linux and macOS
    import fcntl

    def _lock(file: BinaryIO) -> None:
        """Claim the file, or raise OSError if another program has it."""
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


class DatabaseInUseError(StartupError):
    """Raised when another Mavis is already using the database."""


def lock_file_for(database_path: Path) -> Path:
    """Return the empty file whose lock stands for the database."""
    return database_path.with_name(f"{database_path.name}.lock")


@contextmanager
def only_user_of(database_path: Path) -> Iterator[None]:
    """Hold the database until the block ends, so that no other Mavis can use it.

    An emergency stop in one window would not reach another, so there is only ever one. The
    operating system releases the lock even if Mavis crashes, so it can never be left behind.

    Raises:
        DatabaseInUseError: Another Mavis has it.
    """
    path = lock_file_for(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as file:
        try:
            _lock(file)
        except OSError as error:
            raise DatabaseInUseError(
                f"Mavis is already running with {database_path}. Close it first."
            ) from error
        yield
