"""Unit coverage for the static digital-home domain models."""

from __future__ import annotations

from types import MappingProxyType
import unittest

from mavis.home import (
    Device,
    DeviceAction,
    DeviceState,
    DeviceType,
    Home,
    HouseholdMember,
    HouseholdRole,
    InvalidHomeModelError,
    Room,
)


class DigitalHomeModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.kitchen = Room(room_id="kitchen", name="Kitchen")
        self.owner = HouseholdMember(
            member_id="nathaniel",
            display_name="Nathaniel",
            role=HouseholdRole.OWNER,
        )
        self.kitchen_light = Device(
            device_id="kitchen-main-light",
            name="Kitchen Main Light",
            device_type=DeviceType.LIGHT,
            room_id="kitchen",
            supported_actions={
                DeviceAction.READ_STATE,
                DeviceAction.SET_POWER,
                DeviceAction.SET_BRIGHTNESS,
            },
        )

    def test_home_normalises_ids_and_links_devices_to_known_rooms(self) -> None:
        home = Home(
            home_id="  MAVIS-HOME ",
            name="  MAVIS Home ",
            rooms=[self.kitchen],
            members=[self.owner],
            devices=[self.kitchen_light],
        )

        self.assertEqual("mavis-home", home.home_id)
        self.assertEqual("MAVIS Home", home.name)
        self.assertEqual(self.kitchen, home.room_by_id(" KITCHEN "))
        self.assertEqual(
            self.kitchen_light,
            home.device_by_id("kitchen-main-light"),
        )

    def test_home_rejects_a_device_assigned_to_an_unknown_room(self) -> None:
        unassigned_device = Device(
            device_id="garage-light",
            name="Garage Light",
            device_type=DeviceType.LIGHT,
            room_id="garage",
        )

        with self.assertRaisesRegex(InvalidHomeModelError, "known room"):
            Home(
                home_id="mavis-home",
                name="MAVIS Home",
                rooms=[self.kitchen],
                devices=[unassigned_device],
            )

    def test_home_rejects_duplicate_entity_ids(self) -> None:
        duplicate_kitchen = Room(room_id="KITCHEN", name="Second Kitchen")

        with self.assertRaisesRegex(InvalidHomeModelError, "duplicate IDs"):
            Home(
                home_id="mavis-home",
                name="MAVIS Home",
                rooms=[self.kitchen, duplicate_kitchen],
            )

    def test_device_converts_declared_actions_to_an_immutable_set(self) -> None:
        device = Device(
            device_id="desk-lamp",
            name="Desk Lamp",
            device_type="light",
            room_id="kitchen",
            supported_actions=["read-state", "set-power"],
        )

        self.assertEqual(DeviceType.LIGHT, device.device_type)
        self.assertEqual(
            frozenset({DeviceAction.READ_STATE, DeviceAction.SET_POWER}),
            device.supported_actions,
        )

    def test_device_state_freezes_values(self) -> None:
        state = DeviceState(
            device_id="kitchen-main-light",
            values={" Power ": True, "brightness": 60},
        )

        self.assertIsInstance(state.values, MappingProxyType)
        self.assertTrue(state.values["power"])
        self.assertEqual(60, state.values["brightness"])

        with self.assertRaises(TypeError):
            state.values["brightness"] = 20  # type: ignore[index]

    def test_device_state_rejects_duplicate_normalised_keys(self) -> None:
        with self.assertRaisesRegex(InvalidHomeModelError, "duplicate"):
            DeviceState(
                device_id="kitchen-main-light",
                values={"power": True, " POWER ": False},
            )

    def test_models_reject_invalid_identifiers(self) -> None:
        with self.assertRaises(InvalidHomeModelError):
            Room(room_id="not a valid id", name="Kitchen")

        with self.assertRaises(InvalidHomeModelError):
            DeviceState(device_id="kitchen-light", values={"not valid": True})


if __name__ == "__main__":
    unittest.main()
