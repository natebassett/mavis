"""The private files Mavis keeps: one SQLite database, and where it is safe to put it."""

from mavis.database.backup import backup_path_for
from mavis.database.connection import Database
from mavis.database.lock import DatabaseInUseError, only_user_of
from mavis.database.moving import move_private_data, refuse_to_start_without
from mavis.database.synced import syncing_service
from mavis.database.upgrades import DatabaseUpgradeError

__all__ = [
    "Database",
    "DatabaseInUseError",
    "DatabaseUpgradeError",
    "backup_path_for",
    "move_private_data",
    "only_user_of",
    "refuse_to_start_without",
    "syncing_service",
]
