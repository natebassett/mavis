"""Makes the database of an earlier version, to test upgrades."""

import sqlite3
from contextlib import closing
from pathlib import Path

_VERSION_0_2_0 = Path(__file__).with_name("version_0_2_0.sql")


def make_old_database(path):
    """Create a database as version 0.2.0 left it, with an invented conversation in it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(_VERSION_0_2_0.read_text(encoding="utf-8"))


def contents(path, table):
    """Return every row of a table as a dictionary, oldest first."""
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]


def version_of(path):
    """Return the version number saved in a database."""
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("PRAGMA user_version").fetchone()[0]
