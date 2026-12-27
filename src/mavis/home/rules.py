"""Typed commands and deterministic rules for simulated home devices."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from mavis.capabilities import RiskLevel
from mavis.home.errors import (
    DeviceActionValidationError,
    InvalidActionParametersError,
    InvalidDeviceDefinitionError,
    InvalidDeviceStateError,
    InvalidHomeModelError,
    UnsupportedDeviceActionError,
)
from mavis.home.models import Device, DeviceAction, DeviceState, DeviceType
from mavis.validation import freeze_mapping, normalise_identifier, set_fields

_FIELDS_BY_ACTION = {
    DeviceAction.SET_POWER: "power",
    DeviceAction.SET_BRIGHTNESS: "brightness",
    DeviceAction.SET_LOCK_STATE: "locked",
}

_ACTIONS_BY_DEVICE_TYPE: Mapping[DeviceType, frozenset[DeviceAction]] = MappingProxyType(
    {
        DeviceType.LIGHT: frozenset(
            {
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
                DeviceAction.SET_BRIGHTNESS,
            }
        ),
        DeviceType.SWITCH: frozenset({DeviceAction.READ_STATE, DeviceAction.SET_POWER}),
        DeviceType.LOCK: frozenset({DeviceAction.READ_STATE, DeviceAction.SET_LOCK_STATE}),
        DeviceType.SENSOR: frozenset({DeviceAction.READ_STATE}),
    }
)


@dataclass(frozen=True, slots=True)
class DeviceCommand:
    """A validated request to perform one action on one simulated device."""

    device_id: str
    action: DeviceAction
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        try:
            device_id = normalise_identifier(self.device_id, "device_id", InvalidHomeModelError)
            parameters = freeze_mapping(
                self.parameters, "parameters", InvalidHomeModelError, normalise_keys=True
            )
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

        set_fields(self, device_id=device_id, action=action, parameters=parameters)


class DeviceActionRules:
    """Validate device declarations, state snapshots, and action parameters."""

    @staticmethod
    def allowed_actions_for(device_type: DeviceType) -> frozenset[DeviceAction]:
        """Return the action vocabulary supported by a device category."""
        try:
            normalised_type = DeviceType(device_type)
        except ValueError as error:
            raise InvalidDeviceDefinitionError(f"Unknown device type: {device_type!r}.") from error

        return _ACTIONS_BY_DEVICE_TYPE[normalised_type]

    @classmethod
    def validate_device(cls, device: Device) -> None:
        """Validate that a device declares a safe action subset for its type."""
        if not isinstance(device, Device):
            raise InvalidDeviceDefinitionError("device must be a Device value.")

        allowed_actions = cls.allowed_actions_for(device.device_type)
        unsupported_actions = device.supported_actions - allowed_actions

        if unsupported_actions:
            names = ", ".join(sorted(action.value for action in unsupported_actions))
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
            raise InvalidDeviceStateError("Device state must match the device being validated.")

        if not state.values:
            raise InvalidDeviceStateError(
                f"Device '{device.device_id}' must have at least one state value."
            )

        for key, value in state.values.items():
            if not isinstance(value, (str, int, float, bool, type(None))):
                raise InvalidDeviceStateError(f"State field '{key}' must contain a scalar value.")

        if device.device_type in {DeviceType.LIGHT, DeviceType.SWITCH}:
            cls._require_boolean_state(device, state, "power")

        if device.device_type is DeviceType.LIGHT and (
            DeviceAction.SET_BRIGHTNESS in device.supported_actions
        ):
            if not cls._valid_field("brightness", state.values.get("brightness")):
                raise InvalidDeviceStateError(
                    f"Light '{device.device_id}' requires brightness from 0 to 100."
                )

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
            raise DeviceActionValidationError("command must be a DeviceCommand value.")

        if command.device_id != device.device_id:
            raise DeviceActionValidationError(
                "Device command must target the device being validated."
            )

        if command.action not in device.supported_actions:
            raise UnsupportedDeviceActionError(
                f"Device '{device.device_id}' does not support '{command.action.value}'."
            )

        if command.action is DeviceAction.READ_STATE:
            cls._require_parameters(command, expected_keys=frozenset())
            return MappingProxyType({})

        key = _FIELDS_BY_ACTION.get(command.action)
        if key is None:
            raise UnsupportedDeviceActionError(
                f"Action '{command.action.value}' has no device rule."
            )

        cls._require_parameters(command, expected_keys=frozenset({key}))
        if not cls._valid_field(key, command.parameters[key]):
            expected = "an integer between 0 and 100" if key == "brightness" else "a boolean"
            raise InvalidActionParametersError(f"{key} must be {expected}.")
        return command.parameters

    @staticmethod
    def risk_of(device: Device, command: DeviceCommand) -> RiskLevel:
        """Return the risk of a valid command."""
        if device.device_type is DeviceType.LIGHT:
            return RiskLevel.LOW
        if command.action is DeviceAction.SET_LOCK_STATE and not command.parameters["locked"]:
            return RiskLevel.HIGH
        # A switch can power anything. Locks and sensors reveal whether anyone is home.
        return RiskLevel.MEDIUM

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
    def _valid_field(key: str, value: Any) -> bool:
        if key == "brightness":
            return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100
        return isinstance(value, bool)

    @classmethod
    def _require_boolean_state(cls, device: Device, state: DeviceState, key: str) -> None:
        if not cls._valid_field(key, state.values.get(key)):
            raise InvalidDeviceStateError(
                f"{device.device_type.value} device '{device.device_id}' requires "
                f"a boolean '{key}' state."
            )
