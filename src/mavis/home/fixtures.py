"""Deterministic, fictional household fixtures for the MAVIS sandbox."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from mavis.home.errors import InvalidHomeModelError, InvalidSceneError
from mavis.home.models import (
    Device,
    DeviceAction,
    DeviceState,
    DeviceType,
    Home,
    HouseholdMember,
    HouseholdRole,
    Room,
    _as_tuple,
    _normalise_identifier,
)
from mavis.home.rules import DeviceActionRules, DeviceCommand
from mavis.home.scenes import Scene


@dataclass(frozen=True, slots=True)
class DigitalHomeFixture:
    """A validated household, complete state baseline, and named scene catalog.

    Each call to :func:`create_default_fixture` returns a fresh fixture. This
    makes test setup repeatable while leaving state changes to the later
    simulator component.
    """

    home: Home
    initial_states: Mapping[str, DeviceState]
    scenes: tuple[Scene, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.home, Home):
            raise InvalidHomeModelError("home must be a Home value.")

        if not isinstance(self.initial_states, Mapping):
            raise InvalidHomeModelError("initial_states must be a mapping.")

        normalised_states: dict[str, DeviceState] = {}

        for device_id, state in self.initial_states.items():
            if not isinstance(device_id, str) or not device_id.strip():
                raise InvalidHomeModelError(
                    "initial_states keys must be non-empty device IDs."
                )

            if not isinstance(state, DeviceState):
                raise InvalidHomeModelError(
                    "initial_states values must be DeviceState values."
                )

            normalised_device_id = device_id.strip().lower()

            if normalised_device_id != state.device_id:
                raise InvalidHomeModelError(
                    "Each initial state key must match its DeviceState device_id."
                )

            normalised_states[normalised_device_id] = state

        known_device_ids = {device.device_id for device in self.home.devices}
        state_device_ids = set(normalised_states)

        if known_device_ids != state_device_ids:
            missing_ids = known_device_ids - state_device_ids
            unknown_ids = state_device_ids - known_device_ids
            details: list[str] = []

            if missing_ids:
                details.append(f"missing: {', '.join(sorted(missing_ids))}")

            if unknown_ids:
                details.append(f"unknown: {', '.join(sorted(unknown_ids))}")

            raise InvalidHomeModelError(
                "Initial states must cover exactly the fixture's devices "
                f"({'; '.join(details)})."
            )

        for device in self.home.devices:
            DeviceActionRules.validate_device(device)
            DeviceActionRules.validate_state(
                device,
                normalised_states[device.device_id],
            )

        try:
            scenes = _as_tuple(self.scenes, "scenes")
        except InvalidHomeModelError as error:
            raise InvalidSceneError(str(error)) from error

        if not all(isinstance(scene, Scene) for scene in scenes):
            raise InvalidSceneError("Fixture scenes must contain Scene values.")

        scene_ids = [scene.scene_id for scene in scenes]
        if len(scene_ids) != len(set(scene_ids)):
            raise InvalidSceneError("Fixture scenes must have unique identifiers.")

        for scene in scenes:
            scene.validate_for_home(self.home)

        object.__setattr__(self, "scenes", scenes)
        object.__setattr__(
            self,
            "initial_states",
            MappingProxyType(normalised_states),
        )

    def state_for(self, device_id: str) -> DeviceState | None:
        """Return a fixture's baseline state for a device, if it exists."""
        if not isinstance(device_id, str):
            raise InvalidHomeModelError("device_id must be a string.")

        return self.initial_states.get(device_id.strip().lower())

    def scene_for(self, scene_id: str) -> Scene | None:
        """Look up an immutable scene by its canonical identifier."""
        normalised_id = _normalise_identifier(scene_id, "scene_id")
        return next(
            (scene for scene in self.scenes if scene.scene_id == normalised_id),
            None,
        )


def create_default_fixture() -> DigitalHomeFixture:
    """Create the standard deterministic MAVIS sandbox household.

    The household is intentionally fictional and compact. Its rooms and device
    types are sufficient to exercise the first simulator without modelling a
    real user's home.
    """
    rooms = (
        Room(room_id="kitchen", name="Kitchen"),
        Room(room_id="living-room", name="Living Room"),
        Room(room_id="bedroom", name="Bedroom"),
        Room(room_id="entrance", name="Entrance"),
    )

    members = (
        HouseholdMember(
            member_id="mavis-owner",
            display_name="MAVIS Owner",
            role=HouseholdRole.OWNER,
        ),
        HouseholdMember(
            member_id="mavis-guest",
            display_name="MAVIS Guest",
            role=HouseholdRole.GUEST,
        ),
    )

    devices = (
        Device(
            device_id="kitchen-main-light",
            name="Kitchen Main Light",
            device_type=DeviceType.LIGHT,
            room_id="kitchen",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
                DeviceAction.SET_BRIGHTNESS,
            },
        ),
        Device(
            device_id="kitchen-coffee-switch",
            name="Kitchen Coffee Switch",
            device_type=DeviceType.SWITCH,
            room_id="kitchen",
            supported_actions={DeviceAction.READ_STATE, DeviceAction.SET_POWER},
        ),
        Device(
            device_id="living-room-lamp",
            name="Living Room Lamp",
            device_type=DeviceType.LIGHT,
            room_id="living-room",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
                DeviceAction.SET_BRIGHTNESS,
            },
        ),
        Device(
            device_id="living-room-sensor",
            name="Living Room Sensor",
            device_type=DeviceType.SENSOR,
            room_id="living-room",
            supported_actions={DeviceAction.READ_STATE},
        ),
        Device(
            device_id="bedroom-light",
            name="Bedroom Light",
            device_type=DeviceType.LIGHT,
            room_id="bedroom",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
                DeviceAction.SET_BRIGHTNESS,
            },
        ),
        Device(
            device_id="entrance-door-lock",
            name="Entrance Door Lock",
            device_type=DeviceType.LOCK,
            room_id="entrance",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_LOCK_STATE,
            },
        ),
    )

    home = Home(
        home_id="mavis-sandbox-home",
        name="MAVIS Sandbox Home",
        rooms=rooms,
        members=members,
        devices=devices,
    )

    initial_states = {
        "kitchen-main-light": DeviceState(
            device_id="kitchen-main-light",
            values={"power": False, "brightness": 0},
        ),
        "kitchen-coffee-switch": DeviceState(
            device_id="kitchen-coffee-switch",
            values={"power": False},
        ),
        "living-room-lamp": DeviceState(
            device_id="living-room-lamp",
            values={"power": False, "brightness": 0},
        ),
        "living-room-sensor": DeviceState(
            device_id="living-room-sensor",
            values={"temperature-celsius": 20.0, "motion-detected": False},
        ),
        "bedroom-light": DeviceState(
            device_id="bedroom-light",
            values={"power": False, "brightness": 0},
        ),
        "entrance-door-lock": DeviceState(
            device_id="entrance-door-lock",
            values={"locked": True},
        ),
    }

    scenes = (
        Scene(
            scene_id="movie-time",
            name="Movie Time",
            commands=(
                DeviceCommand(
                    "living-room-lamp", DeviceAction.SET_POWER, {"power": True}
                ),
                DeviceCommand(
                    "living-room-lamp", DeviceAction.SET_BRIGHTNESS, {"brightness": 35}
                ),
                DeviceCommand(
                    "kitchen-main-light", DeviceAction.SET_POWER, {"power": False}
                ),
            ),
        ),
        Scene(
            scene_id="bedtime",
            name="Bedtime",
            commands=(
                DeviceCommand(
                    "kitchen-main-light", DeviceAction.SET_POWER, {"power": False}
                ),
                DeviceCommand(
                    "living-room-lamp", DeviceAction.SET_POWER, {"power": False}
                ),
                DeviceCommand(
                    "bedroom-light", DeviceAction.SET_POWER, {"power": False}
                ),
                DeviceCommand(
                    "kitchen-coffee-switch", DeviceAction.SET_POWER, {"power": False}
                ),
                DeviceCommand(
                    "entrance-door-lock", DeviceAction.SET_LOCK_STATE, {"locked": True}
                ),
            ),
        ),
    )

    return DigitalHomeFixture(home=home, initial_states=initial_states, scenes=scenes)
