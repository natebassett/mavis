"""Unit coverage for the deterministic in-memory home simulator."""

from __future__ import annotations

from types import MappingProxyType
import unittest

from app.home import (
    HomeSimulator,
    InvalidHomeModelError,
    InvalidStateChangeError,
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
        transition = self.simulator.update_state(
            "kitchen-main-light",
            {"power": True, "brightness": 50},
        )

        self.assertFalse(
            self.fixture.state_for("kitchen-main-light").values["power"]
        )
        self.assertFalse(transition.previous_state.values["power"])
        self.assertTrue(transition.current_state.values["power"])
        self.assertEqual(("brightness", "power"), transition.changed_fields)
        self.assertTrue(transition.changed)

    def test_update_merges_values_and_preserves_unmodified_fields(self) -> None:
        transition = self.simulator.update_state(
            "living-room-lamp",
            {" Brightness ": 40},
        )

        self.assertFalse(transition.current_state.values["power"])
        self.assertEqual(40, transition.current_state.values["brightness"])
        self.assertEqual(("brightness",), transition.changed_fields)
        self.assertEqual(
            transition.current_state,
            self.simulator.state_for("living-room-lamp"),
        )

    def test_no_op_update_returns_an_unchanged_transition(self) -> None:
        transition = self.simulator.update_state(
            "entrance-door-lock",
            {"locked": True},
        )

        self.assertFalse(transition.changed)
        self.assertEqual((), transition.changed_fields)

    def test_simulator_rejects_empty_or_structurally_invalid_changes(self) -> None:
        with self.assertRaises(InvalidStateChangeError):
            self.simulator.update_state("bedroom-light", {})

        with self.assertRaises(InvalidStateChangeError):
            self.simulator.update_state(
                "bedroom-light",
                {"invalid key": True},
            )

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

        self.simulator.update_state("bedroom-light", {"power": True})

        self.assertFalse(snapshot["bedroom-light"].values["power"])
        self.assertTrue(self.simulator.state_for("bedroom-light").values["power"])

    def test_simulator_instances_do_not_share_runtime_state(self) -> None:
        other_simulator = HomeSimulator.with_default_fixture()
        self.simulator.update_state("kitchen-main-light", {"power": True})

        self.assertTrue(
            self.simulator.state_for("kitchen-main-light").values["power"]
        )
        self.assertFalse(
            other_simulator.state_for("kitchen-main-light").values["power"]
        )


if __name__ == "__main__":
    unittest.main()
