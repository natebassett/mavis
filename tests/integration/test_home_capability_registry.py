"""Integration coverage for the real home adapter and capability registry."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from mavis.capabilities import (
    CapabilityConfiguration,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityStatus,
)
from mavis.home import HomeCapability, HomeSimulator


class HomeCapabilityRegistryIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.simulator = HomeSimulator.with_default_fixture()
        self.registry = CapabilityRegistry([HomeCapability(self.simulator)])

    def test_registered_home_executes_an_action_and_reads_its_updated_state(self) -> None:
        before = self.simulator.snapshot()
        request = CapabilityRequest(
            "home",
            "set-brightness",
            {"device_id": "living-room-lamp", "brightness": 35},
            context={"scenario": "dim living-room lamp"},
            request_id="dim-lamp",
        )

        result = self.registry.execute(request)
        read_result = self.registry.execute(
            CapabilityRequest("home", "read-state", {"device_id": "living-room-lamp"})
        )

        self.assertEqual(("home",), self.registry.names())
        self.assertTrue(result.was_successful)
        self.assertEqual(request.request_id, result.request_id)
        self.assertEqual(request.capability, result.capability)
        self.assertEqual(request.action, result.action)
        self.assertEqual({"power": False, "brightness": 0}, result.data["previous_state"])
        self.assertEqual({"power": False, "brightness": 35}, result.data["state"])
        self.assertEqual(("brightness",), result.data["changed_fields"])
        self.assertTrue(read_result.was_successful)
        self.assertEqual(result.data["state"], read_result.data["state"])
        self.assertIsNone(read_result.data["previous_state"])
        self.assertEqual(
            {key: state for key, state in before.items() if key != "living-room-lamp"},
            {
                key: state
                for key, state in self.simulator.snapshot().items()
                if key != "living-room-lamp"
            },
        )

    def test_expected_failures_remain_correlated_and_do_not_change_state(self) -> None:
        cases = (
            ("delete-home", {}, CapabilityStatus.UNSUPPORTED, "action_unsupported"),
            ("read-state", {"device_id": "missing"}, CapabilityStatus.REJECTED, "unknown_device"),
            (
                "set-power",
                {"device_id": "kitchen-main-light", "power": "yes"},
                CapabilityStatus.REJECTED,
                "invalid_action_parameters",
            ),
            (
                "set-power",
                {"device_id": "living-room-sensor", "power": True},
                CapabilityStatus.UNSUPPORTED,
                "unsupported_device_action",
            ),
        )
        before = self.simulator.snapshot()
        for action, parameters, status, error_code in cases:
            with self.subTest(action=action, parameters=parameters):
                request = CapabilityRequest("home", action, parameters)

                result = self.registry.execute(request)

                self.assertEqual(status, result.status)
                self.assertEqual(error_code, result.error_code)
                self.assertEqual(request.request_id, result.request_id)
                self.assertEqual(request.capability, result.capability)
                self.assertEqual(request.action, result.action)
                self.assertEqual(before, self.simulator.snapshot())

    def test_disabled_home_never_calls_the_simulator(self) -> None:
        self.registry.configure(CapabilityConfiguration("home", enabled=False))
        before = self.simulator.snapshot()
        with patch.object(self.simulator, "perform_action") as perform_action:
            result = self.registry.execute(
                CapabilityRequest(
                    "home", "set-power", {"device_id": "kitchen-main-light", "power": True}
                )
            )

        self.assertEqual(CapabilityStatus.REJECTED, result.status)
        self.assertEqual("capability_disabled", result.error_code)
        perform_action.assert_not_called()
        self.assertEqual(before, self.simulator.snapshot())

    def test_separate_registries_have_isolated_simulated_homes(self) -> None:
        other_simulator = HomeSimulator.with_default_fixture()
        other_registry = CapabilityRegistry([HomeCapability(other_simulator)])

        self.registry.execute(
            CapabilityRequest(
                "home", "set-power", {"device_id": "kitchen-main-light", "power": True}
            )
        )
        other_result = other_registry.execute(
            CapabilityRequest("home", "read-state", {"device_id": "kitchen-main-light"})
        )

        self.assertFalse(other_result.data["state"]["power"])
        self.assertTrue(self.simulator.state_for("kitchen-main-light").values["power"])


if __name__ == "__main__":
    unittest.main()
