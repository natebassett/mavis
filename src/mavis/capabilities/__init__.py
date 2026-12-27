"""Public contracts for MAVIS capabilities.

A capability is a replaceable adapter that performs one bounded kind of
action. The Phase 2 framework deliberately contains no real-world adapters;
simulated and hardware-backed implementations will use these same contracts.
"""

from mavis.capabilities.base import Capability
from mavis.capabilities.contracts import (
    CapabilityConfiguration,
    CapabilityRequest,
    CapabilityResult,
    CapabilityStatus,
)
from mavis.capabilities.errors import (
    CapabilityContractError,
    CapabilityError,
    CapabilityExecutionError,
    CapabilityNotFoundError,
    CapabilityRegistrationError,
    InvalidCapabilityRequestError,
)
from mavis.capabilities.registry import CapabilityRegistry

__all__ = [
    "Capability",
    "CapabilityConfiguration",
    "CapabilityContractError",
    "CapabilityError",
    "CapabilityExecutionError",
    "CapabilityNotFoundError",
    "CapabilityRegistrationError",
    "CapabilityRegistry",
    "CapabilityRequest",
    "CapabilityResult",
    "CapabilityStatus",
    "InvalidCapabilityRequestError",
]
