"""Suggests a routine for what one person often changes together, if they asked for that."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from enum import StrEnum

from mavis.actions import AuditTrail
from mavis.capabilities import Source
from mavis.clock import Clock
from mavis.database import Database
from mavis.home import DeviceAction, DeviceCommand, DigitalHomeError
from mavis.routines.finding import LOOK_BACK_DAYS, Change, find_habits
from mavis.routines.store import RoutineStore
from mavis.when import to_local

# Locks and sensors would show when somebody is home.
_LOOKED_AT = frozenset({DeviceAction.SET_POWER, DeviceAction.SET_BRIGHTNESS})
# How long a suggestion stays away if it got no answer.
_AGAIN_AFTER = timedelta(days=7)


class Answer(StrEnum):
    """What somebody said to a suggestion."""

    NONE = "none"
    YES = "yes"
    NO = "no"


@dataclass(frozen=True, slots=True)
class Suggestion:
    """Changes that could be a routine, and on how many days they were made together."""

    commands: tuple[DeviceCommand, ...]
    days: int
    answer: Answer = Answer.NONE


class Habits:
    """Each person's choice to be learned from, and what was suggested to them.

    The changes themselves stay in the record of actions, so this keeps no copy of them.
    """

    def __init__(
        self,
        database: Database,
        audit: AuditTrail,
        routines: RoutineStore,
        *,
        clock: Clock,
        zone: tzinfo | None = None,
    ) -> None:
        self._database = database
        self._audit = audit
        self._routines = routines
        self._clock = clock
        self._zone = zone

    def is_on(self, member_id: str) -> bool:
        """Whether this person wants their habits learned. Nobody does until they say so."""
        with self._database.connect() as connection:
            query = "SELECT is_on FROM habit_settings WHERE member_id = ?"
            row = connection.execute(query, (member_id,)).fetchone()
        return row is not None and bool(row["is_on"])

    def switch(self, member_id: str, is_on: bool) -> None:
        """Start or stop learning one person's habits."""
        with self._database.connect() as connection:
            connection.execute(
                "INSERT INTO habit_settings (member_id, is_on) VALUES (?, ?) "
                "ON CONFLICT (member_id) DO UPDATE SET is_on = excluded.is_on",
                (member_id, is_on),
            )

    def suggest(self, member_id: str, just_done: DeviceCommand) -> Suggestion | None:
        """Return a habit that this change has just completed, and note that it was suggested.

        There is at most one suggestion a day, and none like a routine or an earlier one that
        was answered.
        """
        now = self._clock()
        today = self._day(now)
        # What is not to be suggested, each as the set of its steps.
        known = [set(map(_to_text, routine.commands)) for routine in self._routines.all()]
        for row in self._rows(member_id):
            at = datetime.fromisoformat(row["at"])
            if self._day(at) == today:
                return None
            if row["answer"] != Answer.NONE or now - at < _AGAIN_AFTER:
                known.append(set(json.loads(row["steps"])))

        changes = tuple(self._changes_by(member_id, now))
        for habit in find_habits(changes, today):
            is_completed_now = (
                habit.steps[-1] == _to_text(just_done) and habit.last_at == changes[-1].at
            )
            if not is_completed_now or _is_like_any(habit.steps, known):
                continue
            commands = tuple(map(_to_command, habit.steps))
            try:
                self._routines.checked(commands)
            except DigitalHomeError:
                continue
            suggestion = Suggestion(commands, habit.days)
            self.answer(member_id, suggestion, Answer.NONE)
            return suggestion
        return None

    def answer(self, member_id: str, suggestion: Suggestion, answer: Answer) -> None:
        """Save what this person said to a suggestion."""
        steps = json.dumps([_to_text(command) for command in suggestion.commands])
        with self._database.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO habit_suggestions (member_id, steps, days, answer, at) "
                "VALUES (?, ?, ?, ?, ?)",
                (member_id, steps, suggestion.days, answer, _utc(self._clock())),
            )

    def suggested(self, member_id: str) -> tuple[Suggestion, ...]:
        """Return everything that was suggested to this person, newest first."""
        return tuple(
            Suggestion(
                tuple(map(_to_command, json.loads(row["steps"]))),
                row["days"],
                Answer(row["answer"]),
            )
            for row in self._rows(member_id)
        )

    def erase(self, member_id: str) -> None:
        """Forget every suggestion and answer, and never look at anything from before now."""
        with self._database.erasing() as connection:
            connection.execute("DELETE FROM habit_suggestions WHERE member_id = ?", (member_id,))
            connection.execute(
                "INSERT INTO habit_settings (member_id, is_on, learn_from) VALUES (?, FALSE, ?) "
                "ON CONFLICT (member_id) DO UPDATE SET learn_from = excluded.learn_from",
                (member_id, _utc(self._clock())),
            )

    def _rows(self, member_id: str) -> list:
        with self._database.connect() as connection:
            query = "SELECT * FROM habit_suggestions WHERE member_id = ? ORDER BY at DESC"
            return connection.execute(query, (member_id,)).fetchall()

    def _changes_by(self, member_id: str, now: datetime) -> Iterable[Change]:
        """Return what this person changed, in words that needed no guess, since they allow it."""
        with self._database.connect() as connection:
            query = "SELECT learn_from FROM habit_settings WHERE member_id = ?"
            row = connection.execute(query, (member_id,)).fetchone()
        after = now - timedelta(days=LOOK_BACK_DAYS + 1)
        if row and row["learn_from"]:
            after = max(after, datetime.fromisoformat(row["learn_from"]))
        for event in self._audit.done_by(member_id, Source.PHRASE, after):
            # More than one step is a scene, which is already one thing to say.
            if len(event.steps) == 1 and event.steps[0]["action"] in _LOOKED_AT:
                step = event.steps[0]
                command = DeviceCommand(step["target"], step["action"], step["parameters"])
                yield Change(event.at, self._day(event.at), _to_text(command))

    def _day(self, moment: datetime) -> date:
        return to_local(moment, self._zone).date()


def _is_like_any(steps: Iterable[str], others: Iterable[set[str]]) -> bool:
    """Whether more than half of the steps are also in one of the others."""
    steps = set(steps)
    return any(2 * len(steps & other) > len(steps) for other in others)


def _to_text(command: DeviceCommand) -> str:
    """Return the same text for the same command, so that it can be counted and saved."""
    return json.dumps([command.device_id, command.action, dict(command.parameters)])


def _to_command(text: str) -> DeviceCommand:
    return DeviceCommand(*json.loads(text))


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()
