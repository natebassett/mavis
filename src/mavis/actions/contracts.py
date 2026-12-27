"""An action and the stages it passes through."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from mavis.actions.policy import Decision
from mavis.capabilities import CapabilityRequest, CapabilityResult, PlannedStep


class Stage(StrEnum):
    """Where an action has got to."""

    PLANNED = "planned"
    WAITING = "waiting"
    APPROVED = "approved"
    RUNNING = "running"
    # An action ends in one of these.
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUSED = "refused"
    CANCELLED = "cancelled"
    DRY_RUN = "dry-run"


@dataclass(frozen=True, slots=True)
class Action:
    """One request and everything decided about it so far. ``message`` can be shown to the user."""

    request: CapabilityRequest
    stage: Stage
    message: str
    at: datetime
    steps: tuple[PlannedStep, ...] = ()
    decision: Decision | None = None
    result: CapabilityResult | None = None
    answer_by: datetime | None = None

    @property
    def changes_state(self) -> bool:
        """Whether any step does more than read."""
        return any(not step.read_only for step in self.steps)

    @property
    def summary(self) -> str:
        """The steps in words, such as "turn off the Bedroom Light and lock the Front Door"."""
        *others, last = [step.summary for step in self.steps] or [
            self.request.action.replace("-", " ")
        ]
        return f"{', '.join(others)} and {last}" if others else last
