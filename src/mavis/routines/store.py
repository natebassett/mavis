"""Keeps taught routines in the database, and turns them back into scenes."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC
from sqlite3 import Row
from typing import Any

from mavis.capabilities import RiskLevel
from mavis.clock import Clock, system_clock
from mavis.database import Database
from mavis.home import (
    DeviceActionRules,
    DeviceCommand,
    DigitalHomeError,
    Home,
    InvalidSceneError,
    Scene,
    UnknownDeviceError,
    UnknownSceneError,
    describe_command,
)

# More are hard to check before saying yes to them.
MOST_STEPS = 5


@dataclass(frozen=True, slots=True)
class Routine:
    """A phrase and what it does. ``commands`` is empty if they could not be read."""

    id: int
    phrase: str
    commands: tuple[DeviceCommand, ...]

    @property
    def scene_id(self) -> str:
        """The ID to start it with. A routine that is taught again gets a new one."""
        return f"routine-{self.id}"


class RoutineStore:
    """Every taught routine. They belong to the home, like its built-in scenes."""

    def __init__(self, database: Database, home: Home, *, clock: Clock = system_clock) -> None:
        self._database = database
        self._home = home
        self._clock = clock

    def save(self, phrase: str, commands: Sequence[DeviceCommand], taught_by: str) -> None:
        """Save a routine, in place of any other with the same phrase.

        Raises:
            DigitalHomeError: This home cannot do it, or it is not allowed in a routine.
        """
        steps = json.dumps([self._step(command) for command in self.checked(commands).commands])
        with self._database.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO routines (phrase, steps, taught_by, taught_at) "
                "VALUES (?, ?, ?, ?)",
                (phrase, steps, taught_by, self._clock().astimezone(UTC).isoformat()),
            )

    def checked(self, commands: Sequence[DeviceCommand]) -> Scene:
        """Return the commands as a scene, if they may be a routine in this home.

        Raises:
            DigitalHomeError: The message says why not, in words for the person teaching.
        """
        if len(commands) > MOST_STEPS:
            raise InvalidSceneError(f"A routine can have at most {MOST_STEPS} steps.")
        # The name goes into the record of actions, so it does not give the phrase away.
        scene = Scene("routine", "The routine", tuple(commands))
        if RiskLevel.HIGH in {self._step(command)["risk"] for command in scene.commands}:
            raise InvalidSceneError(
                "I cannot put unlocking in a routine, because a short phrase should not hide it."
            )
        return scene

    def all(self) -> tuple[Routine, ...]:
        """Return every routine by phrase, including any whose steps cannot be read."""
        with self._database.connect() as connection:
            rows = connection.execute("SELECT * FROM routines ORDER BY phrase").fetchall()
        return tuple(map(_to_routine, rows))

    def find(self, phrase: str) -> Routine | None:
        """Return the routine with exactly this phrase, if there is one."""
        with self._database.connect() as connection:
            query = "SELECT * FROM routines WHERE phrase = ?"
            row = connection.execute(query, (phrase,)).fetchone()
        return _to_routine(row) if row else None

    def describe(self, commands: Sequence[DeviceCommand]) -> tuple[str, ...]:
        """Return each command in words, such as "turn off the Kitchen Main Light"."""
        devices = (self._home.device_by_id(command.device_id) for command in commands)
        return tuple(
            describe_command(device, command) if device else "change a device that has gone"
            for device, command in zip(devices, commands, strict=True)
        )

    def remove(self, routine: Routine) -> bool:
        """Delete a routine. Returns False if it was taught again or removed meanwhile."""
        with self._database.connect() as connection:
            cursor = connection.execute("DELETE FROM routines WHERE id = ?", (routine.id,))
            return cursor.rowcount > 0

    def scene_for(self, scene_id: str) -> Scene:
        """Return a routine as a scene, if every device is still as it was when it was taught.

        Raises:
            UnknownSceneError: There is no such routine.
            InvalidSceneError: A device is missing or different, or the row is damaged.
        """
        with self._database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM routines WHERE 'routine-' || id = ?", (scene_id,)
            ).fetchone()
        if row is None:
            raise UnknownSceneError("I no longer have that routine, so nothing was changed.")
        try:
            scene = self.checked(_to_routine(row).commands)
            if [self._step(command) for command in scene.commands] == json.loads(row["steps"]):
                return scene
        except DigitalHomeError:
            pass
        raise InvalidSceneError(
            "Something in that routine is missing or different since I was taught it, so nothing "
            "was changed. Please teach it to me again."
        )

    def _step(self, command: DeviceCommand) -> dict[str, Any]:
        """Return a valid command with what its device is now, so that a change is noticed."""
        device = self._home.device_by_id(command.device_id)
        if device is None:
            raise UnknownDeviceError(f"Unknown device: {command.device_id!r}.")
        DeviceActionRules.state_changes_for(device, command)
        return {
            "device_id": command.device_id,
            "action": command.action.value,
            "parameters": dict(command.parameters),
            "name": device.name,
            "type": device.device_type.value,
            "risk": DeviceActionRules.risk_of(device, command).value,
        }


def _to_routine(row: Row) -> Routine:
    try:
        commands = tuple(
            DeviceCommand(step["device_id"], step["action"], step["parameters"])
            for step in json.loads(row["steps"])
        )
    except (ValueError, TypeError, KeyError, DigitalHomeError):
        # One damaged row must not stop Mavis, or hide the other routines.
        commands = ()
    return Routine(row["id"], row["phrase"], commands)
