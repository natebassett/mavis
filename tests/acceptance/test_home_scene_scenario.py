"""A deterministic evening scene scenario, without a model or hardware."""

from __future__ import annotations

import unittest

from mavis.capabilities import CapabilityRegistry, CapabilityRequest
from mavis.home import DeviceType, HomeCapability, HomeSimulator


class HomeSceneScenarioTests(unittest.TestCase):
    def test_movie_time_then_bedtime_changes_only_the_declared_simulated_targets(self) -> None:
        simulator = HomeSimulator.with_default_fixture()
        registry = CapabilityRegistry([HomeCapability(simulator)])
        sensor_before = simulator.state_for("living-room-sensor")

        for device in simulator.home.devices:
            if device.device_type in (DeviceType.LIGHT, DeviceType.SWITCH):
                request = CapabilityRequest(
                    "home", "set-power", {"device_id": device.device_id, "power": True}
                )
            elif device.device_type is DeviceType.LOCK:
                request = CapabilityRequest(
                    "home", "set-lock-state", {"device_id": device.device_id, "locked": False}
                )
            else:
                continue
            self.assertTrue(registry.execute(request).was_successful)

        movie = registry.execute(
            CapabilityRequest(
                "home", "apply-scene", {"scene_id": "movie-time"}, request_id="evening-movie"
            )
        )
        self.assertTrue(movie.was_successful)
        self.assertEqual("evening-movie", movie.request_id)
        self.assertEqual(
            {"power": True, "brightness": 35}, dict(simulator.state_for("living-room-lamp").values)
        )
        self.assertFalse(simulator.state_for("kitchen-main-light").values["power"])
        self.assertFalse(simulator.state_for("entrance-door-lock").values["locked"])

        bedtime = registry.execute(
            CapabilityRequest(
                "home", "apply-scene", {"scene_id": "bedtime"}, request_id="evening-bedtime"
            )
        )
        self.assertTrue(bedtime.was_successful)
        self.assertEqual("evening-bedtime", bedtime.request_id)
        self.assertEqual(5, len(bedtime.data["results"]))
        self.assertEqual(
            ("living-room-lamp", "bedroom-light", "kitchen-coffee-switch", "entrance-door-lock"),
            bedtime.data["changed_device_ids"],
        )
        for device in simulator.home.devices:
            state = simulator.state_for(device.device_id)
            if device.device_type in (DeviceType.LIGHT, DeviceType.SWITCH):
                self.assertFalse(state.values["power"])
            elif device.device_type is DeviceType.LOCK:
                self.assertTrue(state.values["locked"])
        self.assertEqual(35, simulator.state_for("living-room-lamp").values["brightness"])
        self.assertEqual(sensor_before, simulator.state_for("living-room-sensor"))

        repeat = registry.execute(CapabilityRequest("home", "apply-scene", {"scene_id": "bedtime"}))
        self.assertTrue(repeat.was_successful)
        self.assertFalse(repeat.data["changed"])


if __name__ == "__main__":
    unittest.main()
