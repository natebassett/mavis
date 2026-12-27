"""Answers questions about what Mavis did, what is waiting and whether it works."""

from __future__ import annotations

from collections.abc import Callable

from mavis.actions import ActionService, AuditTrail, SafetyPolicy
from mavis.capabilities import Requester
from mavis.conversation.topic import Topic, exact
from mavis.conversation.waiting import WaitingPlace
from mavis.diagnostics import Diagnostics


class RecordTalk(Topic):
    """Reports from the record of actions, for people who live here."""

    def __init__(
        self,
        actions: ActionService,
        policy: SafetyPolicy,
        audit: AuditTrail,
        waiting: WaitingPlace,
        diagnostics: Diagnostics,
    ) -> None:
        self._actions = actions
        self._policy = policy
        self._audit = audit
        self._waiting = waiting
        self._diagnostics = diagnostics
        self.commands = exact(
            {
                "why|why did you do that|why not|explain|what happened|what did you do": (
                    self._for_residents(self._explain_latest)
                ),
                "history|show history|what have you done": self._for_residents(self._list_recent),
                "waiting|pending|what is waiting|what's waiting": (
                    self._for_residents(self._list_waiting)
                ),
                "status|system status|diagnostics|health|are you online|are you ok": self.status,
            }
        )

    def status(self, requester: Requester) -> str:
        """Say whether every part works, without details for someone who does not live here."""
        if not self._policy.may_see_records(requester):
            return "I am running."
        return self._diagnostics.report()

    def _for_residents(self, report: Callable[[Requester], str]) -> Callable[[Requester], str]:
        """Wrap a report that can show who was home."""

        def checked(requester: Requester) -> str:
            if not self._policy.may_see_records(requester):
                return "Only people who live here can ask about that."
            return report(requester)

        return checked

    def _explain_latest(self, reader: Requester) -> str:
        latest = self._audit.recent(limit=1)
        if not latest:
            return "I have not done anything."
        return self._audit.explain(latest[0].request_id, reader)

    def _list_recent(self, reader: Requester) -> str:
        lines = [
            f"  {event.at.astimezone():%d %b %H:%M}  {event.stage:<9}  {event.summary}"
            for event in self._audit.recent()
        ]
        return "\n".join(["Newest first:", *lines]) if lines else "I have not done anything."

    def _list_waiting(self, reader: Requester) -> str:
        if actions := self._actions.waiting():
            return "\n".join(["Waiting for a yes or no:", *(f"  {a.summary}" for a in actions)])
        question = self._waiting.question_for(reader)
        return f"I asked you: {question.text}" if question else "Nothing is waiting."
