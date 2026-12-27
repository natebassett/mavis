"""Unit coverage for digital-home device commands and action rules."""

from __future__ import annotations

import unittest
from types import MappingProxyType

from mavis.home import (
    Device,
    DeviceAction,
    DeviceActionRules,
    DeviceCommand,
    DeviceState,
    DeviceType,
    InvalidActionParametersError,
    InvalidDeviceDefinitionError,
    InvalidDeviceStateError,
    UnsupportedDeviceActionError,
    create_default_fixture,
)


class DeviceActionRulesTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture = create_default_fixture()
        self.light = fixture.home.device_by_id("kitchen-main-light")
        self.switch = fixture.home.device_by_id("kitchen-coffee-switch")
        self.lock = fixture.home.device_by_id("entrance-door-lock")
        self.sensor = fixture.home.device_by_id("living-room-sensor")

    def test_command_normalises_and_freezes_parameters(self) -> None:
        command = DeviceCommand(
            device_id=" KITCHEN-MAIN-LIGHT ",
            action="set-power",
            parameters={" Power ": True},
        )

        self.assertEqual("kitchen-main-light", command.device_id)
        self.assertEqual(DeviceAction.SET_POWER, command.action)
        self.assertIsInstance(command.parameters, MappingProxyType)
        self.assertEqual({"power": True}, dict(command.parameters))

    def test_command_freezes_nested_parameter_values(self) -> None:
        values = [{" Nested Key ": {1}}]
        command = DeviceCommand("kitchen-main-light", DeviceAction.SET_POWER, {" Power ": values})
        values[0][" Nested Key "].add(2)

        self.assertIsInstance(command.parameters["power"], tuple)
        nested = command.parameters["power"][0]
        self.assertIsInstance(nested, MappingProxyType)
        self.assertIsInstance(nested[" Nested Key "], frozenset)
        self.assertEqual(frozenset({1}), nested[" Nested Key "])

    def test_allowed_actions_are_specific_to_device_type(self) -> None:
        self.assertIn(
            DeviceAction.SET_BRIGHTNESS,
            DeviceActionRules.allowed_actions_for(DeviceType.LIGHT),
        )
        self.assertEqual(
            frozenset({DeviceAction.READ_STATE}),
            DeviceActionRules.allowed_actions_for(DeviceType.SENSOR),
        )

    def test_device_definition_rejects_action_unsupported_by_type(self) -> None:
        invalid_sensor = Device(
            device_id="invalid-sensor",
            name="Invalid Sensor",
            device_type=DeviceType.SENSOR,
            room_id="living-room",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
            },
        )

        with self.assertRaises(InvalidDeviceDefinitionError):
            DeviceActionRules.validate_device(invalid_sensor)

    def test_every_device_must_declare_read_state(self) -> None:
        unreadable_light = Device(
            device_id="unreadable-light",
            name="Unreadable Light",
            device_type=DeviceType.LIGHT,
            room_id="kitchen",
            supported_actions={DeviceAction.SET_POWER},
        )

        with self.assertRaisesRegex(InvalidDeviceDefinitionError, "read-state"):
            DeviceActionRules.validate_device(unreadable_light)

    def test_unsupported_action_is_rejected_before_state_changes(self) -> None:
        command = DeviceCommand(
            device_id=self.sensor.device_id,
            action=DeviceAction.SET_POWER,
            parameters={"power": True},
        )

        with self.assertRaises(UnsupportedDeviceActionError):
            DeviceActionRules.state_changes_for(self.sensor, command)

    def test_power_and_lock_actions_require_boolean_parameters(self) -> None:
        with self.assertRaisesRegex(InvalidActionParametersError, "true or false"):
            DeviceActionRules.state_changes_for(
                self.switch,
                DeviceCommand(
                    self.switch.device_id,
                    DeviceAction.SET_POWER,
                    {"power": "yes"},
                ),
            )

        with self.assertRaisesRegex(InvalidActionParametersError, "true or false"):
            DeviceActionRules.state_changes_for(
                self.lock,
                DeviceCommand(
                    self.lock.device_id,
                    DeviceAction.SET_LOCK_STATE,
                    {"locked": 0},
                ),
            )

    def test_brightness_requires_integer_from_zero_to_one_hundred(self) -> None:
        for invalid_value in (-1, 101, 50.5, True):
            with self.subTest(value=invalid_value):
                with self.assertRaises(InvalidActionParametersError):
                    DeviceActionRules.state_changes_for(
                        self.light,
                        DeviceCommand(
                            self.light.device_id,
                            DeviceAction.SET_BRIGHTNESS,
                            {"brightness": invalid_value},
                        ),
                    )

        changes = DeviceActionRules.state_changes_for(
            self.light,
            DeviceCommand(
                self.light.device_id,
                DeviceAction.SET_BRIGHTNESS,
                {"brightness": 75},
            ),
        )
        self.assertEqual({"brightness": 75}, dict(changes))

    def test_action_rejects_missing_or_extra_parameters(self) -> None:
        for parameters in ({}, {"power": True, "unexpected": True}):
            with self.subTest(parameters=parameters):
                with self.assertRaises(InvalidActionParametersError):
                    DeviceActionRules.state_changes_for(
                        self.light,
                        DeviceCommand(
                            self.light.device_id,
                            DeviceAction.SET_POWER,
                            parameters,
                        ),
                    )

    def test_device_state_requires_type_specific_fields(self) -> None:
        with self.assertRaises(InvalidDeviceStateError):
            DeviceActionRules.validate_state(
                self.light,
                DeviceState(self.light.device_id, {"brightness": 50}),
            )

        with self.assertRaises(InvalidDeviceStateError):
            DeviceActionRules.validate_state(
                self.lock,
                DeviceState(self.lock.device_id, {"locked": "yes"}),
            )

        with self.assertRaises(InvalidDeviceStateError):
            DeviceActionRules.validate_state(
                self.sensor,
                DeviceState(self.sensor.device_id, {"reading": [1, 2]}),
            )


if __name__ == "__main__":
    unittest.main()
