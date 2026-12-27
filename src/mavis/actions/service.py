"""The one path every action takes: plan, judge, approve, run."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from mavis.actions.policy import Decision, SafetyPolicy, Verdict
from mavis.capabilities import (
    CapabilityNotFoundError,
    CapabilityPreview,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityResult,
    CapabilityStatus,
    PlannedStep,
    Requester,
)
from mavis.clock import Clock, IdSource, random_id, system_clock

# A "yes" long after the question might be about something else.
APPROVAL_LIFETIME = timedelta(minutes=2)


class ActionNotWaitingError(LookupError):
    """Raised when an action to approve or cancel is not waiting for an answer."""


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
        *others, last = [step.summary for step in self.steps] or [self.request.action]
        return f"{', '.join(others)} and {last}" if others else last


class ActionService:
    """Plans, judges and runs actions. Nothing else may execute a capability."""

    def __init__(
        self,
        registry: CapabilityRegistry,
        policy: SafetyPolicy,
        *,
        clock: Clock = system_clock,
        new_id: IdSource = random_id,
    ) -> None:
        self._registry = registry
        self._policy = policy
        self._clock = clock
        self._new_id = new_id
        self._waiting: dict[str, Action] = {}
        self.stopped = False
        self.dry_run = False

    def submit(
        self, capability: str, action: str, parameters: Mapping[str, Any], requester: Requester
    ) -> Action:
        """Plan and judge a request, then run it, refuse it or leave it waiting for approval.

        Raises:
            InvalidCapabilityRequestError: The request is malformed.
        """
        request = self._new_request(capability, action, parameters, requester)
        preview = self._preview(request)
        planned = Action(request, Stage.PLANNED, "Planned.", self._clock(), preview.steps)
        self._move(planned, Stage.PLANNED, "Planned.")
        if preview.refusal is not None:
            return self._finish(planned, preview.refusal)

        decision = self._policy.decide(requester, preview.steps)
        judged = replace(planned, decision=decision)
        if decision.verdict is Verdict.REFUSE:
            return self._move(judged, Stage.REFUSED, decision.reason)
        # There is no point in asking when the answer cannot lead to anything.
        held = judged.changes_state and (self.stopped or self.dry_run)
        if decision.verdict is Verdict.CONFIRM and not held:
            judged = replace(judged, answer_by=self._clock() + APPROVAL_LIFETIME)
            question = f"This would {judged.summary}. {decision.reason} Shall I go ahead?"
            waiting = self._move(judged, Stage.WAITING, question)
            self._waiting[request.request_id] = waiting
            return waiting
        return self._run(judged)

    def approve(self, request_id: str, approver: Requester) -> Action:
        """Run a waiting action, if this person may approve it. Otherwise it keeps waiting.

        Raises:
            ActionNotWaitingError: The action is unknown, finished or expired.
        """
        action = self._find_waiting(request_id)
        decision = self._policy.decide_approval(approver, action.steps)
        if decision.verdict is not Verdict.ALLOW:
            return self._move(action, Stage.WAITING, decision.reason)

        del self._waiting[request_id]
        # What was approved must be exactly what runs.
        if _commands(self._preview(action.request).steps) != _commands(action.steps):
            reason = "What this would do has changed since I asked. Please ask me again."
            return self._move(action, Stage.REFUSED, reason)
        return self._run(self._move(action, Stage.APPROVED, decision.reason))

    def cancel(self, request_id: str, requester: Requester) -> Action:
        """Drop a waiting action. Anyone may, because it only makes Mavis do less.

        Raises:
            ActionNotWaitingError: The action is unknown, finished or expired.
        """
        action = self._find_waiting(request_id)
        del self._waiting[request_id]
        message = f"Cancelled. I will not {action.summary}."
        return self._move(action, Stage.CANCELLED, message)

    def waiting(self) -> tuple[Action, ...]:
        """Return the actions waiting for approval, oldest first, after dropping expired ones."""
        for request_id, action in list(self._waiting.items()):
            if self._clock() >= action.answer_by:
                del self._waiting[request_id]
                self._move(action, Stage.CANCELLED, "Nobody answered in time.")
        return tuple(self._waiting.values())

    def stop(self, requester: Requester) -> Action:
        """Refuse every change and cancel everything waiting. Anyone may do this."""
        self.stopped = True
        for action in self.waiting():
            self.cancel(action.request.request_id, requester)
        message = "Emergency stop is on. I will not change anything until the owner says resume."
        return self._note("emergency-stop", requester, Stage.SUCCEEDED, message)

    def resume(self, requester: Requester) -> Action:
        """End an emergency stop, if the owner asks."""
        if not self._policy.may_lift_limits(requester):
            message = "Only the owner can end an emergency stop, and not by voice."
            return self._note("resume", requester, Stage.REFUSED, message)
        self.stopped = False
        return self._note("resume", requester, Stage.SUCCEEDED, "I can make changes again.")

    def set_dry_run(self, on: bool, requester: Requester) -> Action:
        """Turn practice mode on for anyone, or off for the owner."""
        name = f"dry-run-{'on' if on else 'off'}"
        if not on and not self._policy.may_lift_limits(requester):
            message = "Only the owner can end a dry run, and not by voice."
            return self._note(name, requester, Stage.REFUSED, message)
        self.dry_run = on
        message = (
            "Dry run is on. I will say what I would do, without doing it."
            if on
            else "Dry run is off. I can make changes again."
        )
        return self._note(name, requester, Stage.SUCCEEDED, message)

    def _run(self, action: Action) -> Action:
        """Execute a judged action. The only place a capability is run."""
        if action.changes_state and self.stopped:
            message = f"Emergency stop is on, so I did not {action.summary}."
            return self._move(action, Stage.REFUSED, message)
        if action.changes_state and self.dry_run:
            first = "ask you first, then " if action.decision.verdict is Verdict.CONFIRM else ""
            message = f"Dry run: nothing changed. I would {first}{action.summary}."
            return self._move(action, Stage.DRY_RUN, message)

        running = self._move(action, Stage.RUNNING, "Started.")
        try:
            result = self._registry.execute(action.request)
        except Exception:
            # Recorded as failed, then raised so that a bug is not hidden.
            self._move(running, Stage.FAILED, "An unexpected error stopped this action.")
            raise
        return self._finish(running, result)

    def _finish(self, action: Action, result: CapabilityResult) -> Action:
        stage = {
            CapabilityStatus.SUCCEEDED: Stage.SUCCEEDED,
            CapabilityStatus.FAILED: Stage.FAILED,
        }.get(result.status, Stage.REFUSED)
        return self._move(replace(action, result=result), stage, result.message)

    def _move(self, action: Action, stage: Stage, message: str) -> Action:
        """Return the action at a new stage."""
        return replace(action, stage=stage, message=message, at=self._clock())

    def _note(self, name: str, requester: Requester, stage: Stage, message: str) -> Action:
        """Treat a change to the service itself as an action, so it is recorded like one."""
        request = self._new_request("mavis", name, {}, requester)
        return self._move(Action(request, stage, message, self._clock()), stage, message)

    def _new_request(
        self, capability: str, action: str, parameters: Mapping[str, Any], requester: Requester
    ) -> CapabilityRequest:
        return CapabilityRequest(
            capability,
            action,
            parameters,
            request_id=self._new_id(),
            requested_at=self._clock(),
            requester=requester,
        )

    def _preview(self, request: CapabilityRequest) -> CapabilityPreview:
        try:
            return self._registry.preview(request)
        except CapabilityNotFoundError as error:
            refusal = CapabilityResult.unsupported(request, str(error), "unknown_capability")
            return CapabilityPreview(request.request_id, refusal=refusal)

    def _find_waiting(self, request_id: str) -> Action:
        for action in self.waiting():
            if action.request.request_id == request_id:
                return action
        raise ActionNotWaitingError(f"No action {request_id!r} is waiting for an answer.")


def _commands(steps: Sequence[PlannedStep]) -> list[tuple[str, str, Mapping[str, Any]]]:
    """Return what the steps do, leaving out how it compares with the current state."""
    return [(step.target, step.action, step.parameters) for step in steps]
