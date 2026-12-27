"""Named settings the user has chosen."""

from mavis.memory.database import Database


class PreferenceStore:
    """Preferences kept in a database as text keys and values."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def set(self, key: str, value: str) -> None:
        """Save a preference, replacing any earlier value."""
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO preferences (preference_key, preference_value) VALUES (?, ?) "
                "ON CONFLICT(preference_key) DO UPDATE SET "
                "preference_value = excluded.preference_value, updated_at = CURRENT_TIMESTAMP",
                (key, value),
            )

    def get(self, key: str) -> str | None:
        """Return a preference's value, or None if it is not set."""
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT preference_value FROM preferences WHERE preference_key = ?", (key,)
            ).fetchone()
            return row["preference_value"] if row else None

    def all(self) -> dict[str, str]:
        """Return every preference, ordered by key."""
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT preference_key, preference_value FROM preferences ORDER BY preference_key"
            )
            return dict(rows.fetchall())

    def delete(self, key: str) -> bool:
        """Remove a preference. Returns False if it was not set."""
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM preferences WHERE preference_key = ?", (key,))
            return cursor.rowcount > 0
