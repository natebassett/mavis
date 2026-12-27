"""Unit coverage for the simulated-home capability boundary."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from mavis.capabilities import (
    CapabilityContractError,
    CapabilityRequest,
    CapabilityStatus,
)
from mavis.home import HomeCapability, HomeSimulationError, HomeSimulator


class HomeCapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.simulator = HomeSimulator.with_default_fixture()
        self.capability = HomeCapability(self.simulator)

    def test_adapter_requires_a_simulator_and_a_matching_request(self) -> None:
        with self.assertRaises(CapabilityContractError):
            HomeCapability(None)

        for request in (
            None,
            CapabilityRequest("other", "set-power", {"power": True}),
        ):
            with self.subTest(request=request):
                with self.assertRaises(CapabilityContractError):
                    self.capability.execute(request)

    def test_read_returns_correlated_state_without_a_transition(self) -> None:
        before = self.simulator.snapshot()
        request = CapabilityRequest(
            " HOME ",
            " READ-STATE ",
            {"device_id": " KITCHEN-MAIN-LIGHT "},
            request_id="read-kitchen-light",
        )

        result = self.capability.execute(request)

        self.assertEqual(CapabilityStatus.SUCCEEDED, result.status)
        self.assertEqual(request.request_id, result.request_id)
        self.assertEqual(request.capability, result.capability)
        self.assertEqual(request.action, result.action)
        self.assertEqual(
            {
                "simulated": True,
                "device_id": "kitchen-main-light",
                "state": {"power": False, "brightness": 0},
                "changed": False,
                "changed_fields": (),
                "previous_state": None,
            },
            dict(result.data),
        )
        self.assertIn("simulated", result.message)
        self.assertEqual(before, self.simulator.snapshot())

    def test_supported_actions_return_before_and_after_state(self) -> None:
        cases = (
            ("kitchen-main-light", "set-power", "power", True, False),
            ("kitchen-coffee-switch", "set-power", "power", True, False),
            ("living-room-lamp", "set-brightness", "brightness", 40, 0),
            ("entrance-door-lock", "set-lock-state", "locked", False, True),
        )
        for device_id, action, field, value, previous_value in cases:
            with self.subTest(device=device_id, action=action):
                result = self.capability.execute(
                    CapabilityRequest(
                        "home", action, {"device_id": device_id, field: value}
                    )
                )

                self.assertEqual(CapabilityStatus.SUCCEEDED, result.status)
                self.assertTrue(result.data["simulated"])
                self.assertTrue(result.data["changed"])
                self.assertEqual((field,), result.data["changed_fields"])
                self.assertEqual(previous_value, result.data["previous_state"][field])
                self.assertEqual(value, result.data["state"][field])
                self.assertEqual(value, self.simulator.state_for(device_id).values[field])

    def test_no_op_is_a_success_with_unchanged_state(self) -> None:
        before = self.simulator.snapshot()

        result = self.capability.execute(
            CapabilityRequest(
                "home", "set-power", {"device_id": "kitchen-main-light", "power": False}
            )
        )

        self.assertTrue(result.was_successful)
        self.assertFalse(result.data["changed"])
        self.assertEqual((), result.data["changed_fields"])
        self.assertEqual(result.data["previous_state"], result.data["state"])
        self.assertIn("already", result.message)
        self.assertEqual(before, self.simulator.snapshot())

    def test_unknown_action_returns_unsupported_without_calling_simulator(self) -> None:
        with patch.object(self.simulator, "perform_action") as perform_action:
            result = self.capability.execute(
                CapabilityRequest("home", "delete-home")
            )

        self.assertEqual(CapabilityStatus.UNSUPPORTED, result.status)
        self.assertEqual("action_unsupported", result.error_code)
        perform_action.assert_not_called()

    def test_device_unsupported_actions_leave_state_unchanged(self) -> None:
        cases = (
            ("living-room-sensor", "set-power", {"power": True}),
            ("entrance-door-lock", "set-power", {"power": True}),
            ("kitchen-coffee-switch", "set-brightness", {"brightness": 20}),
        )
        before = self.simulator.snapshot()
        for device_id, action, parameters in cases:
            with self.subTest(device=device_id, action=action):
                result = self.capability.execute(
                    CapabilityRequest("home", action, {"device_id": device_id, **parameters})
                )

                self.assertEqual(CapabilityStatus.UNSUPPORTED, result.status)
                self.assertEqual("unsupported_device_action", result.error_code)
                self.assertEqual(before, self.simulator.snapshot())

    def test_missing_or_malformed_device_id_is_rejected(self) -> None:
        cases = ({}, *({"device_id": value} for value in (None, 1, True, "", " ", "bad id", {})))
        before = self.simulator.snapshot()
        for parameters in cases:
            with self.subTest(parameters=parameters):
                result = self.capability.execute(
                    CapabilityRequest("home", "read-state", parameters)
                )

                self.assertEqual(CapabilityStatus.REJECTED, result.status)
                self.assertEqual("invalid_action_parameters", result.error_code)
                self.assertEqual(before, self.simulator.snapshot())

    def test_invalid_action_parameters_are_rejected_without_state_changes(self) -> None:
        cases = (
            ("read-state", {"power": True}),
            ("set-power", {}),
            ("set-power", {"power": "yes"}),
            ("set-power", {"power": 1}),
            ("set-power", {"power": True, "unexpected": True}),
            ("set-power", {"power": True, " Power ": False}),
            ("set-power", {1: True}),
            ("set-brightness", {}),
            *(("set-brightness", {"brightness": value}) for value in (-1, 101, True, 40.5)),
        )
        before = self.simulator.snapshot()
        for action, parameters in cases:
            with self.subTest(action=action, parameters=parameters):
                result = self.capability.execute(
                    CapabilityRequest(
                        "home", action, {"device_id": "kitchen-main-light", **parameters}
                    )
                )

                self.assertEqual(CapabilityStatus.REJECTED, result.status)
                self.assertEqual("invalid_action_parameters", result.error_code)
                self.assertEqual(before, self.simulator.snapshot())

    def test_lock_requires_a_boolean_through_the_adapter(self) -> None:
        result = self.capability.execute(
            CapabilityRequest(
                "home", "set-lock-state", {"device_id": "entrance-door-lock", "locked": 0}
            )
        )

        self.assertEqual(CapabilityStatus.REJECTED, result.status)
        self.assertEqual("invalid_action_parameters", result.error_code)
        self.assertTrue(self.simulator.state_for("entrance-door-lock").values["locked"])

    def test_unknown_device_is_rejected(self) -> None:
        before = self.simulator.snapshot()

        result = self.capability.execute(
            CapabilityRequest("home", "read-state", {"device_id": "missing-light"})
        )

        self.assertEqual(CapabilityStatus.REJECTED, result.status)
        self.assertEqual("unknown_device", result.error_code)
        self.assertEqual(before, self.simulator.snapshot())

    def test_parameters_are_copied_and_context_does_not_supply_action_values(self) -> None:
        request = CapabilityRequest(
            "home",
            "set-power",
            {"device_id": "kitchen-main-light", " Power ": True},
            context={"device_id": "entrance-door-lock", "power": False},
        )
        before_parameters = dict(request.parameters)

        result = self.capability.execute(request)

        self.assertTrue(result.was_successful)
        self.assertTrue(result.data["state"]["power"])
        self.assertEqual(before_parameters, dict(request.parameters))
        self.assertTrue(self.simulator.state_for("entrance-door-lock").values["locked"])

        missing_parameter = self.capability.execute(
            CapabilityRequest(
                "home", "set-power", {"device_id": "kitchen-main-light"}, context={"power": False}
            )
        )
        self.assertEqual(CapabilityStatus.REJECTED, missing_parameter.status)
        self.assertTrue(self.simulator.state_for("kitchen-main-light").values["power"])

    def test_result_snapshots_are_isolated_and_json_serialisable(self) -> None:
        request = CapabilityRequest(
            "home", "set-power", {"device_id": "kitchen-main-light", "power": True}
        )
        result = self.capability.execute(request)

        decoded = json.loads(json.dumps(dict(result.data)))
        self.assertEqual({"power": True, "brightness": 0}, decoded["state"])
        self.assertEqual(["power"], decoded["changed_fields"])
        with self.assertRaises(TypeError):
            result.data["changed"] = False

        self.capability.execute(
            CapabilityRequest(
                "home", "set-power", {"device_id": "kitchen-main-light", "power": False}
            )
        )
        self.assertTrue(result.data["state"]["power"])
        result.data["state"]["brightness"] = 99
        result.data["previous_state"]["power"] = True
        self.assertEqual(
            {"power": False, "brightness": 0},
            dict(self.simulator.state_for("kitchen-main-light").values),
        )

    def test_simulation_failure_returns_a_correlated_failed_result(self) -> None:
        before = self.simulator.snapshot()
        request = CapabilityRequest("home", "read-state", {"device_id": "kitchen-main-light"})
        with patch.object(
            self.simulator, "perform_action", side_effect=HomeSimulationError("internal detail")
        ):
            result = self.capability.execute(request)

        self.assertEqual(CapabilityStatus.FAILED, result.status)
        self.assertEqual("home_simulation_failed", result.error_code)
        self.assertEqual(request.request_id, result.request_id)
        self.assertNotIn("internal detail", result.message)
        self.assertEqual(before, self.simulator.snapshot())

    def test_unexpected_programming_errors_are_not_hidden(self) -> None:
        with patch.object(
            self.simulator, "perform_action", side_effect=RuntimeError("programming error")
        ):
            with self.assertRaises(RuntimeError):
                self.capability.execute(
                    CapabilityRequest("home", "read-state", {"device_id": "kitchen-main-light"})
                )


if __name__ == "__main__":
    unittest.main()
