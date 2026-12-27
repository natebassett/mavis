"""Immutable data contracts shared by every MAVIS capability."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from functools import partial
from typing import Any

from mavis.capabilities.errors import InvalidCapabilityRequestError
from mavis.capabilities.requester import Requester
from mavis.clock import random_id, system_clock
from mavis.validation import (
    copy_result_data,
    freeze_mapping,
    normalise_identifier,
    normalise_name,
    set_fields,
)

_identifier = partial(normalise_identifier, error=InvalidCapabilityRequestError, report_empty=True)


def _normalise_timestamp(value: datetime, field_name: str) -> datetime:
    """Require timezone-aware timestamps and store them in UTC."""
    if not isinstance(value, datetime):
        raise InvalidCapabilityRequestError(f"{field_name} must be a datetime.")

    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidCapabilityRequestError(f"{field_name} must be timezone-aware.")

    return value.astimezone(UTC)


class CapabilityStatus(StrEnum):
    """The terminal status of one capability action."""

    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    FAILED = "failed"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class CapabilityConfiguration:
    """Validated, immutable configuration for one registered capability."""

    capability: str
    enabled: bool = True

    def __post_init__(self) -> None:
        set_fields(self, capability=_identifier(self.capability, "capability"))
        if not isinstance(self.enabled, bool):
            raise InvalidCapabilityRequestError("enabled must be a boolean.")


@dataclass(frozen=True, slots=True)
class CapabilityRequest:
    """One person's request to perform a named action through a capability."""

    capability: str
    action: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    context: Mapping[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=random_id)
    requested_at: datetime = field(default_factory=system_clock)
    requester: Requester = field(default_factory=Requester)

    def __post_init__(self) -> None:
        if not isinstance(self.requester, Requester):
            raise InvalidCapabilityRequestError("requester must be a Requester.")
        set_fields(
            self,
            capability=_identifier(self.capability, "capability"),
            action=_identifier(self.action, "action"),
            parameters=freeze_mapping(self.parameters, "parameters", InvalidCapabilityRequestError),
            context=freeze_mapping(self.context, "context", InvalidCapabilityRequestError),
            request_id=normalise_name(self.request_id, "request_id", InvalidCapabilityRequestError),
            requested_at=_normalise_timestamp(self.requested_at, "requested_at"),
        )


@dataclass(frozen=True, slots=True)
class CapabilityResult:
    """The validated, terminal outcome of a capability action."""

    request_id: str
    capability: str
    action: str
    status: CapabilityStatus
    message: str
    data: Mapping[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    completed_at: datetime = field(default_factory=system_clock)

    def __post_init__(self) -> None:
        request_id = normalise_name(self.request_id, "request_id", InvalidCapabilityRequestError)
        capability = _identifier(self.capability, "capability")
        action = _identifier(self.action, "action")

        try:
            status = CapabilityStatus(self.status)
        except ValueError as error:
            raise InvalidCapabilityRequestError(
                f"status must be a CapabilityStatus, not {self.status!r}."
            ) from error

        set_fields(
            self,
            request_id=request_id,
            capability=capability,
            action=action,
            status=status,
            message=normalise_name(self.message, "message", InvalidCapabilityRequestError),
            data=copy_result_data(self.data, "data", InvalidCapabilityRequestError),
            completed_at=_normalise_timestamp(self.completed_at, "completed_at"),
            error_code=None
            if self.error_code is None
            else _identifier(self.error_code, "error_code"),
        )

        if self.status is CapabilityStatus.SUCCEEDED and self.error_code:
            raise InvalidCapabilityRequestError(
                "A successful result must not include an error_code."
            )

    @property
    def was_successful(self) -> bool:
        """Whether the action completed successfully."""
        return self.status is CapabilityStatus.SUCCEEDED

    @classmethod
    def succeeded(
        cls,
        request: CapabilityRequest,
        message: str,
        data: Mapping[str, Any] | None = None,
    ) -> CapabilityResult:
        """Create a successful result linked to a request."""
        return cls._build(request, CapabilityStatus.SUCCEEDED, message, data=data)

    @classmethod
    def rejected(
        cls,
        request: CapabilityRequest,
        message: str,
        error_code: str = "action_rejected",
    ) -> CapabilityResult:
        """Create a result for an action rejected by policy or configuration."""
        return cls._build(request, CapabilityStatus.REJECTED, message, error_code=error_code)

    @classmethod
    def failed(
        cls,
        request: CapabilityRequest,
        message: str,
        error_code: str = "execution_failed",
    ) -> CapabilityResult:
        """Create a result for an attempted action that did not complete."""
        return cls._build(request, CapabilityStatus.FAILED, message, error_code=error_code)

    @classmethod
    def unsupported(
        cls,
        request: CapabilityRequest,
        message: str,
        error_code: str = "action_unsupported",
    ) -> CapabilityResult:
        """Create a result for an action the selected capability does not support."""
        return cls._build(request, CapabilityStatus.UNSUPPORTED, message, error_code=error_code)

    @classmethod
    def _build(
        cls,
        request: CapabilityRequest,
        status: CapabilityStatus,
        message: str,
        *,
        data: Mapping[str, Any] | None = None,
        error_code: str | None = None,
    ) -> CapabilityResult:
        return cls(
            request_id=request.request_id,
            capability=request.capability,
            action=request.action,
            status=status,
            message=message,
            data={} if data is None else data,
            error_code=error_code,
        )
