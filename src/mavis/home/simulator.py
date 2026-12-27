"""Deterministic in-memory state engine for the MAVIS digital home."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from mavis.home.errors import (
    DeviceActionValidationError,
    InvalidHomeModelError,
    InvalidSceneError,
    InvalidStateChangeError,
    UnknownDeviceError,
    UnknownRoomError,
    UnknownSceneError,
)
from mavis.home.fixtures import DigitalHomeFixture, create_default_fixture
from mavis.home.models import Device, DeviceAction, DeviceState, Home, Room, _as_tuple
from mavis.home.rules import DeviceActionRules, DeviceCommand
from mavis.home.scenes import Scene


@dataclass(frozen=True, slots=True)
class StateTransition:
    """An immutable before-and-after record for one simulator state update."""

    device_id: str
    previous_state: DeviceState
    current_state: DeviceState
    changed_fields: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.previous_state, DeviceState):
            raise InvalidStateChangeError(
                "previous_state must be a DeviceState value."
            )

        if not isinstance(self.current_state, DeviceState):
            raise InvalidStateChangeError(
                "current_state must be a DeviceState value."
            )

        if (
            self.device_id != self.previous_state.device_id
            or self.device_id != self.current_state.device_id
        ):
            raise InvalidStateChangeError(
                "A state transition must refer to one matching device."
            )

        object.__setattr__(
            self,
            "changed_fields",
            tuple(sorted(set(self.changed_fields))),
        )

    @property
    def changed(self) -> bool:
        """Whether the update produced at least one observable state change."""
        return bool(self.changed_fields)


@dataclass(frozen=True, slots=True)
class DeviceActionResult:
    """The typed simulator outcome of one validated device command."""

    command: DeviceCommand
    state: DeviceState
    transition: StateTransition | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.command, DeviceCommand):
            raise DeviceActionValidationError(
                "command must be a DeviceCommand value."
            )

        if not isinstance(self.state, DeviceState):
            raise DeviceActionValidationError(
                "state must be a DeviceState value."
            )

        if self.state.device_id != self.command.device_id:
            raise DeviceActionValidationError(
                "Action result state must match the command device."
            )

        is_read = self.command.action is DeviceAction.READ_STATE

        if is_read and self.transition is not None:
            raise DeviceActionValidationError(
                "A read-state result must not contain a state transition."
            )

        if not is_read and self.transition is None:
            raise DeviceActionValidationError(
                "A state-changing action result requires a transition."
            )

        if self.transition is not None and (
            self.transition.device_id != self.command.device_id
            or self.transition.current_state != self.state
        ):
            raise DeviceActionValidationError(
                "Action result transition must match its command and state."
            )

    @property
    def changed(self) -> bool:
        """Whether the validated command changed observable device state."""
        return self.transition is not None and self.transition.changed


@dataclass(frozen=True, slots=True)
class SceneResult:
    """Immutable, ordered per-command outcomes from one committed scene."""

    scene: Scene
    results: tuple[DeviceActionResult, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.scene, Scene):
            raise InvalidSceneError("SceneResult requires a Scene.")

        try:
            results = _as_tuple(self.results, "results")
        except InvalidHomeModelError as error:
            raise InvalidSceneError(str(error)) from error

        if not all(isinstance(result, DeviceActionResult) for result in results):
            raise InvalidSceneError(
                "Scene results must contain DeviceActionResult values."
            )

        if tuple(result.command for result in results) != self.scene.commands:
            raise InvalidSceneError(
                "Scene results must match every command in scene order."
            )

        object.__setattr__(self, "results", results)

    @property
    def changed(self) -> bool:
        """Whether at least one scene command changed observable state."""
        return any(result.changed for result in self.results)

    @property
    def changed_device_ids(self) -> tuple[str, ...]:
        """Unique changed targets in the order their first change occurred."""
        return tuple(
            dict.fromkeys(
                result.command.device_id for result in self.results if result.changed
            )
        )


class HomeSimulator:
    """Own isolated in-memory state for one digital-home fixture.

    The simulator accepts typed device commands and enforces device-specific
    action rules before changing state. Safety policy, persistence, resets, and
    fault injection are intentionally handled by later Phase 2 sections.
    """

    def __init__(self, fixture: DigitalHomeFixture):
        if not isinstance(fixture, DigitalHomeFixture):
            raise InvalidHomeModelError(
                "HomeSimulator requires a DigitalHomeFixture."
            )

        self._fixture = fixture
        self._states = {
            device_id: DeviceState(
                device_id=state.device_id,
                values=dict(state.values),
            )
            for device_id, state in fixture.initial_states.items()
        }

    @classmethod
    def with_default_fixture(cls) -> "HomeSimulator":
        """Create an isolated simulator using the standard sandbox fixture."""
        return cls(create_default_fixture())

    @property
    def home(self) -> Home:
        """Return the immutable household definition used by the simulator."""
        return self._fixture.home

    def device_for(self, device_id: str) -> Device:
        """Return device metadata or raise a simulator-specific lookup error."""
        try:
            device = self.home.device_by_id(device_id)
        except InvalidHomeModelError as error:
            raise UnknownDeviceError(f"Unknown device: {device_id!r}.") from error

        if device is None:
            raise UnknownDeviceError(f"Unknown device: {device_id!r}.")

        return device

    def room_for(self, room_id: str) -> Room:
        """Return room metadata or raise a simulator-specific lookup error."""
        try:
            room = self.home.room_by_id(room_id)
        except InvalidHomeModelError as error:
            raise UnknownRoomError(f"Unknown room: {room_id!r}.") from error

        if room is None:
            raise UnknownRoomError(f"Unknown room: {room_id!r}.")

        return room

    def state_for(self, device_id: str) -> DeviceState:
        """Return the current immutable state snapshot for one known device."""
        device = self.device_for(device_id)
        return self._states[device.device_id]

    def states_for_room(self, room_id: str) -> tuple[DeviceState, ...]:
        """Return current state snapshots in deterministic home-device order."""
        room = self.room_for(room_id)
        return tuple(
            self._states[device.device_id]
            for device in self.home.devices
            if device.room_id == room.room_id
        )

    def snapshot(self) -> Mapping[str, DeviceState]:
        """Return an immutable copy of every current simulator state."""
        return MappingProxyType(dict(self._states))

    def scene_for(self, scene_id: str) -> Scene:
        """Return a fixture scene or raise a typed lookup error."""
        try:
            scene = self._fixture.scene_for(scene_id)
        except InvalidHomeModelError as error:
            raise UnknownSceneError(f"Unknown scene: {scene_id!r}.") from error

        if scene is None:
            raise UnknownSceneError(f"Unknown scene: {scene_id!r}.")

        return scene

    def perform_scene(self, scene: Scene) -> SceneResult:
        """Prepare all commands on copied state, then commit the whole scene.

        No live state is changed until every command, resulting state, and
        scene outcome has been validated. Any exception during preparation
        leaves the original state intact. This guarantee applies to this
        synchronous in-memory simulator, not to future physical devices.
        """
        if not isinstance(scene, Scene):
            raise InvalidSceneError("HomeSimulator requires a Scene.")

        staged_states = dict(self._states)
        results = []
        for command in scene.commands:
            outcome = self._prepare_action(command, staged_states)
            staged_states[command.device_id] = outcome.state
            results.append(outcome)

        result = SceneResult(scene, tuple(results))
        self._states = staged_states
        return result

    def perform_action(self, command: DeviceCommand) -> DeviceActionResult:
        """Validate and execute one typed device command in memory."""
        outcome = self._prepare_action(command, self._states)
        if outcome.transition is not None:
            self._states[command.device_id] = outcome.state
        return outcome

    def _prepare_action(
        self,
        command: DeviceCommand,
        states: Mapping[str, DeviceState],
    ) -> DeviceActionResult:
        """Compute a validated command outcome without changing supplied state."""
        if not isinstance(command, DeviceCommand):
            raise DeviceActionValidationError(
                "HomeSimulator requires a DeviceCommand."
            )

        device = self.device_for(command.device_id)
        current_state = states[device.device_id]
        DeviceActionRules.validate_state(device, current_state)
        state_changes = DeviceActionRules.state_changes_for(device, command)

        if command.action is DeviceAction.READ_STATE:
            return DeviceActionResult(command=command, state=current_state)

        transition = self._prepare_transition(current_state, state_changes)
        DeviceActionRules.validate_state(device, transition.current_state)

        return DeviceActionResult(
            command=command,
            state=transition.current_state,
            transition=transition,
        )

    def _prepare_transition(
        self,
        previous_state: DeviceState,
        changes: Mapping[str, Any],
    ) -> StateTransition:
        """Merge a validated state patch without mutating runtime state.

        This internal primitive is reachable only after device-action rules
        have produced a validated state patch.
        """
        device_id = previous_state.device_id

        if not isinstance(changes, Mapping) or not changes:
            raise InvalidStateChangeError(
                "State changes must be a non-empty mapping."
            )

        try:
            validated_changes = DeviceState(
                device_id=device_id,
                values=changes,
            ).values
            new_values = dict(previous_state.values)
            new_values.update(validated_changes)
            current_state = DeviceState(
                device_id=device_id,
                values=new_values,
            )
        except InvalidHomeModelError as error:
            raise InvalidStateChangeError(
                f"Invalid state change for device '{device_id}'."
            ) from error

        changed_fields = tuple(
            key
            for key, value in validated_changes.items()
            if key not in previous_state.values
            or previous_state.values[key] != value
        )

        return StateTransition(
            device_id=device_id,
            previous_state=previous_state,
            current_state=current_state,
            changed_fields=changed_fields,
        )
