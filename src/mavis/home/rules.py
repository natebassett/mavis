"""Typed commands and deterministic rules for simulated home devices."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping

from mavis.home.errors import (
    DeviceActionValidationError,
    InvalidActionParametersError,
    InvalidDeviceDefinitionError,
    InvalidDeviceStateError,
    InvalidHomeModelError,
    UnsupportedDeviceActionError,
)
from mavis.home.models import (
    Device,
    DeviceAction,
    DeviceState,
    DeviceType,
    _freeze_mapping,
    _normalise_identifier,
)


_ACTIONS_BY_DEVICE_TYPE: Mapping[DeviceType, frozenset[DeviceAction]] = (
    MappingProxyType(
        {
            DeviceType.LIGHT: frozenset(
                {
                    DeviceAction.READ_STATE,
                    DeviceAction.SET_POWER,
                    DeviceAction.SET_BRIGHTNESS,
                }
            ),
            DeviceType.SWITCH: frozenset(
                {DeviceAction.READ_STATE, DeviceAction.SET_POWER}
            ),
            DeviceType.LOCK: frozenset(
                {DeviceAction.READ_STATE, DeviceAction.SET_LOCK_STATE}
            ),
            DeviceType.SENSOR: frozenset({DeviceAction.READ_STATE}),
        }
    )
)


@dataclass(frozen=True, slots=True)
class DeviceCommand:
    """A validated request to perform one action on one simulated device."""

    device_id: str
    action: DeviceAction
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        try:
            device_id = _normalise_identifier(self.device_id, "device_id")
            parameters = _freeze_mapping(self.parameters, "parameters")
        except InvalidHomeModelError as error:
            raise InvalidActionParametersError(
                "Device command identifiers and parameters must be valid."
            ) from error

        try:
            action = DeviceAction(self.action)
        except ValueError as error:
            raise DeviceActionValidationError(
                f"action must be a DeviceAction, not {self.action!r}."
            ) from error

        object.__setattr__(self, "device_id", device_id)
        object.__setattr__(self, "action", action)
        object.__setattr__(self, "parameters", parameters)


class DeviceActionRules:
    """Validate device declarations, state snapshots, and action parameters."""

    @staticmethod
    def allowed_actions_for(device_type: DeviceType) -> frozenset[DeviceAction]:
        """Return the action vocabulary supported by a device category."""
        try:
            normalised_type = DeviceType(device_type)
        except ValueError as error:
            raise InvalidDeviceDefinitionError(
                f"Unknown device type: {device_type!r}."
            ) from error

        return _ACTIONS_BY_DEVICE_TYPE[normalised_type]

    @classmethod
    def validate_device(cls, device: Device) -> None:
        """Validate that a device declares a safe action subset for its type."""
        if not isinstance(device, Device):
            raise InvalidDeviceDefinitionError("device must be a Device value.")

        allowed_actions = cls.allowed_actions_for(device.device_type)
        unsupported_actions = device.supported_actions - allowed_actions

        if unsupported_actions:
            names = ", ".join(
                sorted(action.value for action in unsupported_actions)
            )
            raise InvalidDeviceDefinitionError(
                f"Device '{device.device_id}' declares actions unsupported by "
                f"{device.device_type.value}: {names}."
            )

        if DeviceAction.READ_STATE not in device.supported_actions:
            raise InvalidDeviceDefinitionError(
                f"Device '{device.device_id}' must support read-state."
            )

    @classmethod
    def validate_state(cls, device: Device, state: DeviceState) -> None:
        """Validate required fields and scalar values for one device state."""
        cls.validate_device(device)

        if not isinstance(state, DeviceState):
            raise InvalidDeviceStateError("state must be a DeviceState value.")

        if state.device_id != device.device_id:
            raise InvalidDeviceStateError(
                "Device state must match the device being validated."
            )

        if not state.values:
            raise InvalidDeviceStateError(
                f"Device '{device.device_id}' must have at least one state value."
            )

        for key, value in state.values.items():
            if not isinstance(value, (str, int, float, bool, type(None))):
                raise InvalidDeviceStateError(
                    f"State field '{key}' must contain a scalar value."
                )

        if device.device_type in {DeviceType.LIGHT, DeviceType.SWITCH}:
            cls._require_boolean_state(device, state, "power")

        if device.device_type is DeviceType.LIGHT and (
            DeviceAction.SET_BRIGHTNESS in device.supported_actions
        ):
            cls._require_brightness_state(device, state)

        if device.device_type is DeviceType.LOCK:
            cls._require_boolean_state(device, state, "locked")

    @classmethod
    def state_changes_for(
        cls,
        device: Device,
        command: DeviceCommand,
    ) -> Mapping[str, Any]:
        """Validate a command and return its canonical state patch."""
        cls.validate_device(device)

        if not isinstance(command, DeviceCommand):
            raise DeviceActionValidationError(
                "command must be a DeviceCommand value."
            )

        if command.device_id != device.device_id:
            raise DeviceActionValidationError(
                "Device command must target the device being validated."
            )

        if command.action not in device.supported_actions:
            raise UnsupportedDeviceActionError(
                f"Device '{device.device_id}' does not support "
                f"'{command.action.value}'."
            )

        if command.action is DeviceAction.READ_STATE:
            cls._require_parameters(command, expected_keys=frozenset())
            return MappingProxyType({})

        if command.action is DeviceAction.SET_POWER:
            cls._require_parameters(command, expected_keys=frozenset({"power"}))
            cls._require_boolean_parameter(command, "power")
            return command.parameters

        if command.action is DeviceAction.SET_BRIGHTNESS:
            cls._require_parameters(
                command,
                expected_keys=frozenset({"brightness"}),
            )
            brightness = command.parameters["brightness"]

            if (
                isinstance(brightness, bool)
                or not isinstance(brightness, int)
                or not 0 <= brightness <= 100
            ):
                raise InvalidActionParametersError(
                    "brightness must be an integer between 0 and 100."
                )

            return command.parameters

        if command.action is DeviceAction.SET_LOCK_STATE:
            cls._require_parameters(command, expected_keys=frozenset({"locked"}))
            cls._require_boolean_parameter(command, "locked")
            return command.parameters

        raise UnsupportedDeviceActionError(
            f"Action '{command.action.value}' has no device rule."
        )

    @staticmethod
    def _require_parameters(
        command: DeviceCommand,
        expected_keys: frozenset[str],
    ) -> None:
        actual_keys = frozenset(command.parameters)

        if actual_keys != expected_keys:
            expected = ", ".join(sorted(expected_keys)) or "none"
            actual = ", ".join(sorted(actual_keys)) or "none"
            raise InvalidActionParametersError(
                f"Action '{command.action.value}' expects parameters "
                f"[{expected}], received [{actual}]."
            )

    @staticmethod
    def _require_boolean_parameter(command: DeviceCommand, key: str) -> None:
        if not isinstance(command.parameters[key], bool):
            raise InvalidActionParametersError(f"{key} must be a boolean.")

    @staticmethod
    def _require_boolean_state(
        device: Device,
        state: DeviceState,
        key: str,
    ) -> None:
        if key not in state.values or not isinstance(state.values[key], bool):
            raise InvalidDeviceStateError(
                f"{device.device_type.value} device '{device.device_id}' requires "
                f"a boolean '{key}' state."
            )

    @staticmethod
    def _require_brightness_state(device: Device, state: DeviceState) -> None:
        brightness = state.values.get("brightness")

        if (
            isinstance(brightness, bool)
            or not isinstance(brightness, int)
            or not 0 <= brightness <= 100
        ):
            raise InvalidDeviceStateError(
                f"Light '{device.device_id}' requires brightness from 0 to 100."
            )
