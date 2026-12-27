"""First Phase 2 acceptance scenario, expressed through a safe simulator."""

from __future__ import annotations

import unittest

from mavis.capabilities import CapabilityRegistry, CapabilityRequest, CapabilityStatus
from tests.support.capabilities import EchoCapability


class CapabilityContractScenarioTests(unittest.TestCase):
    def test_simulated_action_returns_an_explainable_terminal_outcome(self) -> None:
        """A user-visible action must produce a linked, inspectable result."""
        registry = CapabilityRegistry([EchoCapability()])
        request = CapabilityRequest(
            capability="echo",
            action="repeat",
            parameters={"value": "MAVIS sandbox ready"},
            context={"scenario": "p2-capability-contract"},
        )

        result = registry.execute(request)

        self.assertEqual(CapabilityStatus.SUCCEEDED, result.status)
        self.assertEqual("MAVIS sandbox ready", result.data["value"])
        self.assertEqual(request.request_id, result.request_id)
        self.assertEqual("Echo completed.", result.message)


if __name__ == "__main__":
    unittest.main()
