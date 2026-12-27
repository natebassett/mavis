"""Read and write each person's reminders in SQLite."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from mavis.database import Database
from mavis.when import Repeat

MAX_TEXT = 200
_MAX_REMINDERS = 50


@dataclass(frozen=True, slots=True)
class Reminder:
    """A saved occurrence with its UTC due time and optional wall-clock schedule."""

    id: int
    text: str = field(repr=False)
    due: datetime
    repeat: Repeat | None
    wall: datetime | None


class ReminderStore:
    """Keep reminder reads and changes scoped to one household member."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(
        self,
        member: str,
        text: str,
        due: datetime,
        repeat: Repeat | None = None,
        wall: datetime | None = None,
    ) -> Reminder | None:
        """Save a reminder, or return None if this person has 50 already."""
        due = due.astimezone(UTC)
        with self._database.connect() as connection:
            count = connection.execute(
                "SELECT count(*) FROM reminders WHERE member_id = ?", (member,)
            ).fetchone()[0]
            if count >= _MAX_REMINDERS:
                return None
            reminder_id = connection.execute(
                "INSERT INTO reminders (member_id, text, due, repeat, wall) VALUES (?, ?, ?, ?, ?)",
                (member, text, due.isoformat(), repeat, _iso_wall(wall)),
            ).lastrowid
        return Reminder(reminder_id, text, due, repeat, wall)

    def list_for(self, member: str, *, due_by: datetime | None = None) -> tuple[Reminder, ...]:
        """Return the person's reminders, optionally only those already due."""
        cutoff = due_by.astimezone(UTC).isoformat() if due_by is not None else None
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT id, text, due, repeat, wall FROM reminders "
                "WHERE member_id = ? AND (? IS NULL OR due <= ?) ORDER BY due, id",
                (member, cutoff, cutoff),
            ).fetchall()
        return tuple(
            Reminder(
                row["id"],
                row["text"],
                datetime.fromisoformat(row["due"]),
                Repeat(row["repeat"]) if row["repeat"] else None,
                datetime.fromisoformat(row["wall"]) if row["wall"] else None,
            )
            for row in rows
        )

    def remove(self, member: str, reminder: Reminder, *, was_shown: bool = False) -> bool:
        """Delete this occurrence if it still matches, and return whether it was deleted.

        A reminder that was shown leaves the backup from before an upgrade alone, or the first
        one would throw that copy away.
        """
        database = self._database
        with database.connect() if was_shown else database.erasing() as connection:
            changed = connection.execute(
                "DELETE FROM reminders WHERE member_id = ? AND id = ? AND due = ? AND wall IS ?",
                (member, reminder.id, reminder.due.isoformat(), _iso_wall(reminder.wall)),
            ).rowcount
        return bool(changed)

    def move(self, member: str, reminder: Reminder, due: datetime, wall: datetime) -> bool:
        """Advance this occurrence if it still matches, and return whether it was moved."""
        with self._database.connect() as connection:
            changed = connection.execute(
                "UPDATE reminders SET due = ?, wall = ? "
                "WHERE member_id = ? AND id = ? AND due = ? AND wall IS ?",
                (
                    due.astimezone(UTC).isoformat(),
                    wall.isoformat(),
                    member,
                    reminder.id,
                    reminder.due.isoformat(),
                    _iso_wall(reminder.wall),
                ),
            ).rowcount
        return bool(changed)


def _iso_wall(wall: datetime | None) -> str | None:
    return wall.isoformat() if wall is not None else None
