"""Named scenes through the real capability adapter and registry."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from mavis.capabilities import (
    CapabilityConfiguration,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityStatus,
)
from mavis.home import (
    DeviceActionRules,
    HomeCapability,
    HomeSimulationError,
    HomeSimulator,
    InvalidSceneError,
)


class HomeSceneCapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.simulator = HomeSimulator.with_default_fixture()
        self.registry = CapabilityRegistry([HomeCapability(self.simulator)])

    def test_named_scene_returns_ordered_correlated_json_friendly_outcomes(self) -> None:
        request = CapabilityRequest(
            " HOME ",
            " APPLY-SCENE ",
            {"scene_id": " MOVIE-TIME "},
            request_id="movie-scene",
        )

        result = self.registry.execute(request)

        self.assertTrue(result.was_successful)
        self.assertEqual(request.request_id, result.request_id)
        self.assertEqual(request.capability, result.capability)
        self.assertEqual(request.action, result.action)
        self.assertTrue(result.data["simulated"])
        self.assertTrue(result.data["changed"])
        self.assertEqual("movie-time", result.data["scene_id"])
        self.assertEqual(("living-room-lamp",), result.data["changed_device_ids"])
        self.assertEqual(
            ("set-power", "set-brightness", "set-power"),
            tuple(r["action"] for r in result.data["results"]),
        )
        self.assertEqual(
            {"power": False, "brightness": 0}, result.data["results"][0]["previous_state"]
        )
        self.assertEqual({"power": True, "brightness": 35}, result.data["results"][1]["state"])
        self.assertEqual("movie-time", json.loads(json.dumps(dict(result.data)))["scene_id"])

    def test_repeated_scene_returns_success_without_changes(self) -> None:
        request = CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
        self.registry.execute(request)
        before = self.simulator.snapshot()

        result = self.registry.execute(request)

        self.assertTrue(result.was_successful)
        self.assertFalse(result.data["changed"])
        self.assertEqual((), result.data["changed_device_ids"])
        self.assertIn("already", result.message)
        self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_parameters_and_unknown_scene_never_execute_a_scene(self) -> None:
        cases = (
            ({}, "invalid_action_parameters"),
            ({"scene_id": None}, "invalid_action_parameters"),
            ({"scene_id": 1}, "invalid_action_parameters"),
            ({"scene_id": "invalid id"}, "invalid_action_parameters"),
            ({"scene_id": "absent"}, "unknown_scene"),
            ({"scene_id": "movie-time", "commands": []}, "invalid_action_parameters"),
            ({"scene_id": "movie-time", "device_id": "bedroom-light"}, "invalid_action_parameters"),
            ({" Scene_ID ": "movie-time"}, "invalid_action_parameters"),
        )
        before = self.simulator.snapshot()
        with patch.object(self.simulator, "perform_scene") as execute:
            for parameters, code in cases:
                with self.subTest(parameters=parameters):
                    request = CapabilityRequest("home", "apply-scene", parameters)
                    result = self.registry.execute(request)
                    self.assertEqual(CapabilityStatus.REJECTED, result.status)
                    self.assertEqual(code, result.error_code)
                    self.assertEqual(request.request_id, result.request_id)
                    self.assertEqual(before, self.simulator.snapshot())
            execute.assert_not_called()

    def test_context_neither_supplies_scene_id_nor_overrides_fixture_commands(self) -> None:
        rejected = self.registry.execute(
            CapabilityRequest("home", "apply-scene", context={"scene_id": "movie-time"})
        )
        self.assertEqual("invalid_action_parameters", rejected.error_code)
        result = self.registry.execute(
            CapabilityRequest(
                "home",
                "apply-scene",
                {"scene_id": "movie-time"},
                context={"scene_id": "bedtime", "commands": [], "approved": True},
            )
        )
        self.assertTrue(result.was_successful)
        self.assertTrue(self.simulator.state_for("living-room-lamp").values["power"])

    def test_disabled_capability_never_calls_scene_execution(self) -> None:
        self.registry.configure(CapabilityConfiguration("home", enabled=False))
        before = self.simulator.snapshot()
        with patch.object(self.simulator, "perform_scene") as execute:
            result = self.registry.execute(
                CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
            )
        self.assertEqual("capability_disabled", result.error_code)
        execute.assert_not_called()
        self.assertEqual(before, self.simulator.snapshot())

    def test_late_typed_failure_returns_correlated_failure_without_partial_changes(self) -> None:
        request = CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
        before = self.simulator.snapshot()
        with patch.object(
            DeviceActionRules,
            "state_changes_for",
            side_effect=[{"power": True}, HomeSimulationError("private failure detail")],
        ):
            result = self.registry.execute(request)

        self.assertEqual(CapabilityStatus.FAILED, result.status)
        self.assertEqual("home_simulation_failed", result.error_code)
        self.assertEqual(request.request_id, result.request_id)
        self.assertNotIn("private failure detail", result.message)
        self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_scene_is_rejected_and_programming_error_is_not_hidden(self) -> None:
        request = CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
        with patch.object(
            self.simulator, "perform_scene", side_effect=InvalidSceneError("invalid scene")
        ):
            result = self.registry.execute(request)
        self.assertEqual(CapabilityStatus.REJECTED, result.status)
        self.assertEqual("invalid_scene", result.error_code)
        self.assertEqual(request.request_id, result.request_id)
        with patch.object(self.simulator, "perform_scene", side_effect=RuntimeError("bug")):
            with self.assertRaises(RuntimeError):
                self.registry.execute(request)

    def test_scene_payloads_are_copies_independent_of_state_and_other_results(self) -> None:
        request = CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
        result = self.registry.execute(request)
        result.data["results"][0]["state"]["power"] = False
        result.data["results"][0]["previous_state"]["power"] = "modified copy"

        self.assertTrue(self.simulator.state_for("living-room-lamp").values["power"])
        self.assertTrue(result.data["results"][1]["previous_state"]["power"])
        later = self.registry.execute(request)
        self.assertTrue(later.data["results"][0]["state"]["power"])
        self.registry.execute(CapabilityRequest("home", "apply-scene", {"scene_id": "bedtime"}))
        self.assertTrue(later.data["results"][0]["state"]["power"])


if __name__ == "__main__":
    unittest.main()
