"""Immutable, ordered scenes built from the existing device command rules."""

from __future__ import annotations

from dataclasses import dataclass

from mavis.home.errors import (
    DeviceActionValidationError,
    InvalidHomeModelError,
    InvalidSceneError,
)
from mavis.home.models import (
    DeviceAction,
    Home,
    _as_tuple,
    _normalise_identifier,
    _normalise_name,
)
from mavis.home.rules import DeviceActionRules, DeviceCommand


@dataclass(frozen=True, slots=True)
class Scene:
    """An ordered collection of desired device changes, without scheduling.

    Different actions may target the same device (power and brightness, for
    example). Repeating an action on that device is rejected so a scene has
    one unambiguous desired value per action. Device support and parameter
    validation require the household and are checked separately.
    """

    scene_id: str
    name: str
    commands: tuple[DeviceCommand, ...]

    def __post_init__(self) -> None:
        try:
            scene_id = _normalise_identifier(self.scene_id, "scene_id")
            name = _normalise_name(self.name, "name")
            commands = _as_tuple(self.commands, "commands")
        except InvalidHomeModelError as error:
            raise InvalidSceneError(str(error)) from error

        if not commands or not all(
            isinstance(command, DeviceCommand) for command in commands
        ):
            raise InvalidSceneError(
                "A scene requires at least one DeviceCommand."
            )

        if any(command.action is DeviceAction.READ_STATE for command in commands):
            raise InvalidSceneError("Scene commands must change device state.")

        targets = [(command.device_id, command.action) for command in commands]
        if len(targets) != len(set(targets)):
            raise InvalidSceneError(
                "A scene must not repeat an action for the same device."
            )

        object.__setattr__(self, "scene_id", scene_id)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "commands", commands)

    def validate_for_home(self, home: Home) -> None:
        """Validate every target and action before a fixture accepts a scene."""
        if not isinstance(home, Home):
            raise InvalidSceneError("Scene validation requires a Home.")

        for command in self.commands:
            device = home.device_by_id(command.device_id)
            if device is None:
                raise InvalidSceneError(
                    f"Scene '{self.scene_id}' targets unknown device "
                    f"'{command.device_id}'."
                )

            try:
                DeviceActionRules.state_changes_for(device, command)
            except DeviceActionValidationError as error:
                raise InvalidSceneError(
                    f"Invalid scene '{self.scene_id}': {error}"
                ) from error
