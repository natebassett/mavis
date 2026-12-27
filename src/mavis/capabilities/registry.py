"""Capability registration, configuration, lookup, and contract enforcement."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from mavis.capabilities.base import Capability
from mavis.capabilities.contracts import (
    CapabilityConfiguration,
    CapabilityPreview,
    CapabilityRequest,
    CapabilityResult,
)
from mavis.capabilities.errors import (
    CapabilityContractError,
    CapabilityNotFoundError,
    CapabilityRegistrationError,
    InvalidCapabilityRequestError,
)
from mavis.clock import Clock, system_clock
from mavis.validation import normalise_identifier


class CapabilityRegistry:
    """Manage the capability adapters available to one MAVIS runtime."""

    def __init__(
        self, capabilities: Iterable[Capability] | None = None, *, clock: Clock = system_clock
    ):
        self._clock = clock
        self._capabilities: dict[str, Capability] = {}
        self._configurations: dict[str, CapabilityConfiguration] = {}

        if capabilities is not None:
            for capability in capabilities:
                self.register(capability)

    def register(
        self,
        capability: Capability,
        configuration: CapabilityConfiguration | None = None,
        *,
        replace: bool = False,
    ) -> None:
        """Register a capability and optionally replace an existing one."""
        if not isinstance(capability, Capability):
            raise CapabilityRegistrationError(
                "A registered capability must inherit from Capability."
            )

        try:
            name = normalise_identifier(
                capability.name, "capability", InvalidCapabilityRequestError, report_empty=True
            )
        except InvalidCapabilityRequestError as error:
            raise CapabilityRegistrationError("A capability must expose a valid name.") from error

        if name in self._capabilities and not replace:
            raise CapabilityRegistrationError(f"Capability '{name}' is already registered.")

        configuration = configuration or CapabilityConfiguration(capability=name)

        if configuration.capability != name:
            raise CapabilityRegistrationError(
                "Capability configuration must target the registered capability."
            )

        self._capabilities[name] = capability
        self._configurations[name] = configuration

    def unregister(self, name: str) -> None:
        """Remove a capability and its configuration from this runtime."""
        normalised_name = self._normalise_name(name)
        self.get(normalised_name)
        del self._capabilities[normalised_name]
        del self._configurations[normalised_name]

    def get(self, name: str) -> Capability:
        """Return a named capability or raise a domain-specific lookup error."""
        normalised_name = self._normalise_name(name)

        try:
            return self._capabilities[normalised_name]
        except KeyError as error:
            raise CapabilityNotFoundError(
                f"Capability '{normalised_name}' is not registered."
            ) from error

    def _normalise_name(self, name: str) -> str:
        """Normalise a public registry lookup name to its canonical identifier."""
        try:
            return normalise_identifier(
                name, "capability", InvalidCapabilityRequestError, report_empty=True
            )
        except InvalidCapabilityRequestError as error:
            raise CapabilityNotFoundError(
                "A valid capability name is required for lookup."
            ) from error

    def configuration_for(self, name: str) -> CapabilityConfiguration:
        """Return the immutable configuration for a registered capability."""
        normalised_name = self._normalise_name(name)
        self.get(normalised_name)
        return self._configurations[normalised_name]

    def configure(self, configuration: CapabilityConfiguration) -> None:
        """Replace configuration for an existing registered capability."""
        self.get(configuration.capability)
        self._configurations[configuration.capability] = configuration

    def names(self) -> tuple[str, ...]:
        """Return stable capability names in deterministic order."""
        return tuple(sorted(self._capabilities))

    def preview(self, request: CapabilityRequest) -> CapabilityPreview:
        """List what a request would do, without changing anything."""
        capability, refusal = self._find(request)
        if refusal is not None:
            return CapabilityPreview(request.request_id, refusal=refusal)

        preview = capability.preview(request)
        if not isinstance(preview, CapabilityPreview) or preview.request_id != request.request_id:
            raise CapabilityContractError(
                f"Capability '{request.capability}' returned an invalid preview."
            )
        if preview.refusal is None:
            return preview
        return replace(preview, refusal=self._checked(preview.refusal, request))

    def execute(self, request: CapabilityRequest) -> CapabilityResult:
        """Execute a request through its enabled capability and validate output."""
        capability, refusal = self._find(request)
        return refusal or self._checked(capability.execute(request), request)

    def _find(self, request: CapabilityRequest) -> tuple[Capability, CapabilityResult | None]:
        """Return the capability a request needs, with a refusal if it is disabled."""
        if not isinstance(request, CapabilityRequest):
            raise CapabilityContractError("The registry requires a CapabilityRequest.")

        capability = self.get(request.capability)
        if self.configuration_for(request.capability).enabled:
            return capability, None
        refusal = CapabilityResult.rejected(
            request,
            f"Capability '{request.capability}' is disabled.",
            error_code="capability_disabled",
        )
        return capability, replace(refusal, completed_at=self._clock())

    def _checked(self, result: CapabilityResult, request: CapabilityRequest) -> CapabilityResult:
        """Refuse a result for a different request, and stamp the time on a valid one."""
        if not isinstance(result, CapabilityResult):
            raise CapabilityContractError(
                f"Capability '{request.capability}' returned an invalid result."
            )

        if (
            result.request_id != request.request_id
            or result.capability != request.capability
            or result.action != request.action
        ):
            raise CapabilityContractError(
                f"Capability '{request.capability}' returned a result for a different request."
            )

        # Stamped here so that every capability uses the same clock.
        return replace(result, completed_at=self._clock())
