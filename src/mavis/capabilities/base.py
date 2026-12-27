"""Abstract interface implemented by all MAVIS capability adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod

from mavis.capabilities.contracts import CapabilityPreview, CapabilityRequest, CapabilityResult


class Capability(ABC):
    """Execute a bounded family of capability actions."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the stable, lower-case identifier for this capability."""

    @abstractmethod
    def preview(self, request: CapabilityRequest) -> CapabilityPreview:
        """List every step the request would take, without changing anything."""

    @abstractmethod
    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute one request and return a result linked to that request."""
