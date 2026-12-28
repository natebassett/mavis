"""Brings an older database up to date without losing anything."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from mavis.database import schema
from mavis.database.backup import back_up
from mavis.errors import StartupError


class DatabaseUpgradeError(StartupError):
    """Raised when a database cannot be read or upgraded. It is left as it was."""


def upgrade(path: Path) -> None:
    """Upgrade a database to the latest version, or create a new one.

    Every change happens in one transaction, after a backup, so a failure at any point leaves the
    old version working and the next start tries again.

    Raises:
        DatabaseUpgradeError: It is damaged, the upgrade failed, or a newer Mavis made it.
    """
    latest = len(schema.UPGRADES)
    try:
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > latest:
                raise DatabaseUpgradeError(
                    f"{path} was made by a newer version of Mavis. Nothing was changed. "
                    "Please update Mavis."
                )
            if version < 0:
                raise DatabaseUpgradeError(
                    f"{path} has an invalid database version. Nothing was changed."
                )
            if version == latest:
                return
            if connection.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]:
                back_up(connection, path)
            connection.execute("BEGIN IMMEDIATE")
            for statements in schema.UPGRADES[version:]:
                for statement in statements:
                    connection.execute(statement)
            # Part of the same transaction, so the number is always true.
            connection.execute(f"PRAGMA user_version = {latest}")
            connection.execute("COMMIT")
    except (sqlite3.Error, OSError) as error:
        raise DatabaseUpgradeError(
            f"{path} could not be opened or upgraded, so it was left as it was: {error}."
        ) from error
