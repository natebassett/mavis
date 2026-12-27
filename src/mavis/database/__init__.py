"""The private files Mavis keeps: one SQLite database, and where it is safe to put it."""

from mavis.database.connection import Database
from mavis.database.lock import DatabaseInUseError, only_user_of
from mavis.database.moving import move_private_data, refuse_to_start_without
from mavis.database.synced import syncing_service

__all__ = [
    "Database",
    "DatabaseInUseError",
    "move_private_data",
    "only_user_of",
    "refuse_to_start_without",
    "syncing_service",
]
