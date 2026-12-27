"""Unit coverage for the deterministic in-memory home simulator."""

from __future__ import annotations

from types import MappingProxyType
import unittest

from mavis.home import (
    DeviceAction,
    DeviceCommand,
    HomeSimulator,
    InvalidHomeModelError,
    InvalidActionParametersError,
    UnsupportedDeviceActionError,
    UnknownDeviceError,
    UnknownRoomError,
    create_default_fixture,
)


class HomeSimulatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = create_default_fixture()
        self.simulator = HomeSimulator(self.fixture)

    def test_simulator_requires_a_valid_fixture(self) -> None:
        with self.assertRaises(InvalidHomeModelError):
            HomeSimulator(object())  # type: ignore[arg-type]

    def test_simulator_starts_from_fixture_without_mutating_it(self) -> None:
        result = self.simulator.perform_action(
            DeviceCommand(
                "kitchen-main-light",
                DeviceAction.SET_POWER,
                {"power": True},
            )
        )
        transition = result.transition

        self.assertFalse(
            self.fixture.state_for("kitchen-main-light").values["power"]
        )
        self.assertFalse(transition.previous_state.values["power"])
        self.assertTrue(transition.current_state.values["power"])
        self.assertEqual(("power",), transition.changed_fields)
        self.assertTrue(result.changed)

    def test_update_merges_values_and_preserves_unmodified_fields(self) -> None:
        result = self.simulator.perform_action(
            DeviceCommand(
                "living-room-lamp",
                DeviceAction.SET_BRIGHTNESS,
                {" Brightness ": 40},
            )
        )
        transition = result.transition

        self.assertFalse(transition.current_state.values["power"])
        self.assertEqual(40, transition.current_state.values["brightness"])
        self.assertEqual(("brightness",), transition.changed_fields)
        self.assertEqual(
            transition.current_state,
            self.simulator.state_for("living-room-lamp"),
        )

    def test_no_op_update_returns_an_unchanged_transition(self) -> None:
        result = self.simulator.perform_action(
            DeviceCommand(
                "entrance-door-lock",
                DeviceAction.SET_LOCK_STATE,
                {"locked": True},
            )
        )
        transition = result.transition

        self.assertFalse(result.changed)
        self.assertEqual((), transition.changed_fields)

    def test_read_action_returns_state_without_a_transition(self) -> None:
        result = self.simulator.perform_action(
            DeviceCommand("living-room-sensor", DeviceAction.READ_STATE)
        )

        self.assertEqual("living-room-sensor", result.state.device_id)
        self.assertIsNone(result.transition)
        self.assertFalse(result.changed)

    def test_invalid_action_does_not_change_simulator_state(self) -> None:
        before = self.simulator.snapshot()

        with self.assertRaises(UnsupportedDeviceActionError):
            self.simulator.perform_action(
                DeviceCommand(
                    "living-room-sensor",
                    DeviceAction.SET_POWER,
                    {"power": True},
                )
            )

        self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_action_parameters_do_not_change_state(self) -> None:
        before = self.simulator.state_for("bedroom-light")

        with self.assertRaises(InvalidActionParametersError):
            self.simulator.perform_action(
                DeviceCommand(
                    "bedroom-light",
                    DeviceAction.SET_BRIGHTNESS,
                    {"brightness": 101},
                )
            )

        self.assertEqual(before, self.simulator.state_for("bedroom-light"))

    def test_unknown_devices_and_rooms_raise_specific_errors(self) -> None:
        with self.assertRaises(UnknownDeviceError):
            self.simulator.state_for("unknown-device")

        with self.assertRaises(UnknownRoomError):
            self.simulator.states_for_room("unknown-room")

    def test_room_query_preserves_household_device_order(self) -> None:
        states = self.simulator.states_for_room("kitchen")

        self.assertEqual(
            ("kitchen-main-light", "kitchen-coffee-switch"),
            tuple(state.device_id for state in states),
        )

    def test_snapshot_is_immutable_and_isolated_from_later_updates(self) -> None:
        snapshot = self.simulator.snapshot()

        self.assertIsInstance(snapshot, MappingProxyType)

        with self.assertRaises(TypeError):
            snapshot["bedroom-light"] = self.simulator.state_for(
                "bedroom-light"
            )  # type: ignore[index]

        self.simulator.perform_action(
            DeviceCommand(
                "bedroom-light",
                DeviceAction.SET_POWER,
                {"power": True},
            )
        )

        self.assertFalse(snapshot["bedroom-light"].values["power"])
        self.assertTrue(self.simulator.state_for("bedroom-light").values["power"])

    def test_simulator_instances_do_not_share_runtime_state(self) -> None:
        other_simulator = HomeSimulator.with_default_fixture()
        self.simulator.perform_action(
            DeviceCommand(
                "kitchen-main-light",
                DeviceAction.SET_POWER,
                {"power": True},
            )
        )

        self.assertTrue(
            self.simulator.state_for("kitchen-main-light").values["power"]
        )
        self.assertFalse(
            other_simulator.state_for("kitchen-main-light").values["power"]
        )


if __name__ == "__main__":
    unittest.main()
