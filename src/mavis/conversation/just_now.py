"""Remembers something for exactly one more message, so that "it" and "that" stay exact."""

from __future__ import annotations

from collections import Counter

from mavis.actions import APPROVAL_LIFETIME
from mavis.capabilities import Requester
from mavis.clock import Clock


class Turns:
    """Counts each person's messages."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self._messages: Counter[str | None] = Counter()

    def begin(self, requester: Requester) -> None:
        """Note that this person has sent another message."""
        self._messages[requester.known_member_id] += 1

    def number(self, requester: Requester) -> int:
        """Return how many messages this person has sent."""
        return self._messages[requester.known_member_id]


class JustNow[T]:
    """Holds what one person just did. It is gone after their next message or two minutes."""

    def __init__(self, turns: Turns) -> None:
        self._turns = turns
        self._held: tuple[T, Requester, int] | None = None

    def set(self, value: T, requester: Requester) -> None:
        """Hold something for this person, unless Mavis is not sure who they are."""
        if requester.known_member_id is not None:
            self._held = (value, requester, self._turns.number(requester))
            self._until = self._turns.clock() + APPROVAL_LIFETIME

    def get(self, requester: Requester) -> T | None:
        """Return what this person did with their last message, if it is recent."""
        return self._from(requester, 1)

    def now(self, requester: Requester) -> T | None:
        """Return what this person did with the message that is being answered."""
        return self._from(requester, 0)

    def _from(self, requester: Requester, messages_ago: int) -> T | None:
        if self._held is None or self._turns.clock() >= self._until:
            return None
        value, owner, number = self._held
        is_theirs = owner.known_member_id == requester.known_member_id
        is_from_then = self._turns.number(requester) == number + messages_ago
        return value if is_theirs and is_from_then else None
