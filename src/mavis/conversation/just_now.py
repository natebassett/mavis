"""Remembers something for exactly one more message, so that "it" and "that" stay exact."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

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
    """Holds what each person just did. It is gone after their next message or two minutes."""

    def __init__(self, turns: Turns) -> None:
        self._turns = turns
        # By member: what they did, with which message, and until when it counts.
        self._held: dict[str, tuple[T, int, datetime]] = {}

    def set(self, value: T, requester: Requester) -> None:
        """Hold something for this person, unless Mavis is not sure who they are."""
        if (member := requester.known_member_id) is not None:
            until = self._turns.clock() + APPROVAL_LIFETIME
            self._held[member] = (value, self._turns.number(requester), until)

    def get(self, requester: Requester) -> T | None:
        """Return what this person did with their last message, if it is recent."""
        return self._from(requester, 1)

    def now(self, requester: Requester) -> T | None:
        """Return what this person did with the message that is being answered."""
        return self._from(requester, 0)

    def _from(self, requester: Requester, messages_ago: int) -> T | None:
        held = self._held.get(requester.known_member_id)
        if held is None:
            return None
        value, number, until = held
        is_from_then = self._turns.number(requester) == number + messages_ago
        return value if is_from_then and self._turns.clock() < until else None
