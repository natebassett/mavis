"""Integration coverage across fixtures, rules, and simulator state."""

from __future__ import annotations

import unittest

from mavis.home import (
    DeviceAction,
    DeviceCommand,
    HomeSimulator,
    UnsupportedDeviceActionError,
)


class HomeSimulatorActionIntegrationTests(unittest.TestCase):
    def test_valid_command_moves_from_fixture_state_to_valid_runtime_state(self) -> None:
        simulator = HomeSimulator.with_default_fixture()

        result = simulator.perform_action(
            DeviceCommand(
                device_id="kitchen-coffee-switch",
                action=DeviceAction.SET_POWER,
                parameters={"power": True},
            )
        )

        self.assertTrue(result.changed)
        self.assertFalse(result.transition.previous_state.values["power"])
        self.assertTrue(result.state.values["power"])
        self.assertEqual(
            result.state,
            simulator.state_for("kitchen-coffee-switch"),
        )

    def test_unsupported_command_leaves_the_complete_snapshot_unchanged(self) -> None:
        simulator = HomeSimulator.with_default_fixture()
        before = simulator.snapshot()

        with self.assertRaises(UnsupportedDeviceActionError):
            simulator.perform_action(
                DeviceCommand(
                    device_id="entrance-door-lock",
                    action=DeviceAction.SET_POWER,
                    parameters={"power": True},
                )
            )

        self.assertEqual(before, simulator.snapshot())


if __name__ == "__main__":
    unittest.main()
