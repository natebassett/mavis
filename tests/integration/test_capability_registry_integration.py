"""Integration coverage for the registry and a simulated capability adapter."""

from __future__ import annotations

import unittest

from mavis.capabilities import CapabilityConfiguration, CapabilityRegistry, CapabilityRequest
from tests.support.capabilities import RecordingCapability


class CapabilityRegistryIntegrationTests(unittest.TestCase):
    def test_registered_simulator_receives_a_correlated_request(self) -> None:
        simulator = RecordingCapability()
        registry = CapabilityRegistry([simulator])
        request = CapabilityRequest(
            capability="recording",
            action="record-event",
            parameters={"event": "test-harness-ready"},
            context={"scenario": "registry integration"},
        )

        result = registry.execute(request)

        self.assertTrue(result.was_successful)
        self.assertEqual(1, result.data["request_count"])
        self.assertEqual([request], simulator.requests)

    def test_disabled_simulator_is_not_called(self) -> None:
        simulator = RecordingCapability()
        registry = CapabilityRegistry()
        registry.register(
            simulator,
            CapabilityConfiguration(capability="recording", enabled=False),
        )

        result = registry.execute(
            CapabilityRequest(capability="recording", action="record-event")
        )

        self.assertFalse(result.was_successful)
        self.assertEqual("capability_disabled", result.error_code)
        self.assertEqual([], simulator.requests)


if __name__ == "__main__":
    unittest.main()
