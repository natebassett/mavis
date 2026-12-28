"""Immutable data contracts shared by every MAVIS capability."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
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


class Source(StrEnum):
    """What chose an action. Mavis's own code sets it, never the text of a model's answer."""

    # Words that Mavis understands exactly.
    PHRASE = "phrase"
    # A phrase that the owner taught.
    ROUTINE = "routine"
    MODEL = "model"
    # Records from before version 0.3.0 do not say.
    UNKNOWN = "unknown"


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
    source: Source = Source.UNKNOWN

    def __post_init__(self) -> None:
        if not isinstance(self.requester, Requester):
            raise InvalidCapabilityRequestError("requester must be a Requester.")
        if not isinstance(self.source, Source):
            raise InvalidCapabilityRequestError("source must be a Source.")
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


class RiskLevel(IntEnum):
    """How much harm a step could do if it were a mistake."""

    LOW = 1  # Comfort, and easily undone.
    MEDIUM = 2  # Affects security, privacy or equipment.
    HIGH = 3  # Could let someone in or put someone at risk.


@dataclass(frozen=True, slots=True)
class PlannedStep:
    """One thing a request would do, worked out without doing it.

    ``summary`` is an instruction such as "unlock the Entrance Door Lock". ``changes`` holds only
    the values that would really be different afterwards.
    """

    action: str
    target: str
    summary: str
    risk: RiskLevel
    read_only: bool
    parameters: Mapping[str, Any] = field(default_factory=dict)
    changes: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        error = InvalidCapabilityRequestError
        set_fields(
            self,
            action=_identifier(self.action, "action"),
            target=_identifier(self.target, "target"),
            summary=normalise_name(self.summary, "summary", error),
            parameters=freeze_mapping(self.parameters, "parameters", error),
            changes=freeze_mapping(self.changes, "changes", error),
        )
        if not isinstance(self.risk, RiskLevel):
            raise error("risk must be a RiskLevel.")
        if not isinstance(self.read_only, bool):
            raise error("read_only must be a boolean.")
        if self.read_only and self.changes:
            raise error("A read-only step cannot change anything.")


@dataclass(frozen=True, slots=True)
class CapabilityPreview:
    """Every step a request would take, or the result explaining why it cannot run."""

    request_id: str
    steps: tuple[PlannedStep, ...] = ()
    refusal: CapabilityResult | None = None

    def __post_init__(self) -> None:
        if bool(self.steps) == (self.refusal is not None):
            raise InvalidCapabilityRequestError("A preview needs either steps or a refusal.")
        if self.refusal is not None and self.refusal.was_successful:
            raise InvalidCapabilityRequestError("A refusal cannot be a successful result.")
