"""Unit coverage for deterministic digital-home fixture data."""

from __future__ import annotations

import unittest
from types import MappingProxyType

from mavis.home import (
    DeviceState,
    DigitalHomeFixture,
    InvalidHomeModelError,
    create_default_fixture,
)


class DigitalHomeFixtureTests(unittest.TestCase):
    def test_default_fixture_has_a_complete_deterministic_baseline(self) -> None:
        first_fixture = create_default_fixture()
        second_fixture = create_default_fixture()

        self.assertEqual(first_fixture.home, second_fixture.home)
        self.assertEqual(first_fixture.initial_states, second_fixture.initial_states)
        self.assertEqual(4, len(first_fixture.home.rooms))
        self.assertEqual(6, len(first_fixture.home.devices))
        self.assertEqual(
            {device.device_id for device in first_fixture.home.devices},
            set(first_fixture.initial_states),
        )

    def test_default_fixture_uses_safe_expected_initial_states(self) -> None:
        fixture = create_default_fixture()

        self.assertFalse(fixture.state_for("kitchen-main-light").values["power"])
        self.assertEqual(
            20.0,
            fixture.state_for("living-room-sensor").values["temperature-celsius"],
        )
        self.assertTrue(fixture.state_for("entrance-door-lock").values["locked"])

    def test_fixture_state_mapping_is_immutable_and_fresh_per_creation(self) -> None:
        first_fixture = create_default_fixture()
        second_fixture = create_default_fixture()

        self.assertIsInstance(first_fixture.initial_states, MappingProxyType)
        self.assertIsNot(first_fixture, second_fixture)
        self.assertIsNot(
            first_fixture.state_for("kitchen-main-light"),
            second_fixture.state_for("kitchen-main-light"),
        )

        with self.assertRaises(TypeError):
            first_fixture.initial_states["kitchen-main-light"] = DeviceState(
                device_id="kitchen-main-light",
                values={"power": True},
            )  # type: ignore[index]

    def test_home_and_fixture_look_up_objects_by_canonical_id(self) -> None:
        fixture = create_default_fixture()
        home = fixture.home
        self.assertIs(home.rooms[0], home.room_by_id(" KITCHEN "))
        self.assertIs(home.devices[0], home.device_by_id(" KITCHEN-MAIN-LIGHT "))
        self.assertIs(
            fixture.initial_states["kitchen-main-light"],
            fixture.state_for(" KITCHEN-MAIN-LIGHT "),
        )
        self.assertIs(fixture.scenes[0], fixture.scene_for(" MOVIE-TIME "))
        self.assertIsNone(home.room_by_id("absent"))
        self.assertIsNone(home.device_by_id("absent"))
        self.assertIsNone(fixture.scene_for("absent"))

    def test_fixture_returns_none_for_an_unknown_state(self) -> None:
        self.assertIsNone(create_default_fixture().state_for("unknown-device"))

    def test_fixture_rejects_missing_or_mismatched_device_states(self) -> None:
        default_fixture = create_default_fixture()
        missing_state = dict(default_fixture.initial_states)
        missing_state.pop("bedroom-light")

        with self.assertRaisesRegex(InvalidHomeModelError, "missing"):
            DigitalHomeFixture(
                home=default_fixture.home,
                initial_states=missing_state,
            )

        mismatched_state = dict(default_fixture.initial_states)
        mismatched_state["bedroom-light"] = DeviceState(
            device_id="kitchen-main-light",
            values={"power": False},
        )

        with self.assertRaisesRegex(InvalidHomeModelError, "must match"):
            DigitalHomeFixture(
                home=default_fixture.home,
                initial_states=mismatched_state,
            )


if __name__ == "__main__":
    unittest.main()
