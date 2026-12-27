"""The one gate for everything that someone asks Mavis to save, change or delete."""

from __future__ import annotations

from collections.abc import Callable

from mavis.actions import ActionService, SafetyPolicy
from mavis.capabilities import Requester


class SaveGate:
    """Checks who is asking, emergency stop and dry run at the moment something is saved."""

    def __init__(self, policy: SafetyPolicy, actions: ActionService) -> None:
        self._policy = policy
        self._actions = actions

    def save(
        self, requester: Requester, would: str, act: Callable[[], str], *, verb: str = "save"
    ) -> str:
        """Do it and return the reply, or return why it was not done.

        Args:
            requester: Who is asking now, which may be long after a question was asked.
            would: What this does, to finish the sentence "I would ...".
            act: Does it and returns the reply.
            verb: What did not happen, to finish the sentence "I did not ... that".
        """
        return self.refusal(requester, would, verb=verb) or act()

    def refusal(self, requester: Requester, would: str, *, verb: str = "save") -> str | None:
        """Return why this cannot be saved now. Ask first, so no question is asked in vain."""
        if reason := self.not_for(requester):
            return reason
        if self._actions.stopped:
            return f"Emergency stop is on, so I did not {verb} that."
        if self._actions.dry_run:
            return f"Dry run: nothing saved. I would {would}"
        return None

    def not_for(self, requester: Requester) -> str | None:
        """Return why this person cannot keep or see anything personal here, or None if they can."""
        if self._policy.may_keep_personal_data(requester):
            return None
        return "I only keep personal things for people who live here."
