"""Test-only capability adapters used across automated test layers."""

from __future__ import annotations

from mavis.capabilities import Capability, CapabilityRequest, CapabilityResult


class EchoCapability(Capability):
    """In-memory capability that returns one supplied value."""

    @property
    def name(self) -> str:
        return "echo"

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        return CapabilityResult.succeeded(
            request,
            "Echo completed.",
            data={"value": request.parameters.get("value")},
        )


class RecordingCapability(Capability):
    """In-memory adapter that records requests without external side effects."""

    @property
    def name(self) -> str:
        return "recording"

    def __init__(self) -> None:
        self.requests: list[CapabilityRequest] = []

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        self.requests.append(request)
        return CapabilityResult.succeeded(
            request,
            "Simulated action completed.",
            data={"request_count": len(self.requests)},
        )
