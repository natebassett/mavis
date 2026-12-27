"""What every subject Mavis can talk about has in common."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping

from mavis.capabilities import Requester

Command = Callable[[Requester], str]


class Topic:
    """A subject with its own exact commands, and messages that it recognises."""

    # Whole messages, cleaned of courtesies, and what they do.
    commands: Mapping[str, Command] = {}
    # Words that show a message is about this subject, so the phrase of a routine cannot use them.
    about: re.Pattern[str] | None = None

    def answer(self, text: str, requester: Requester) -> str | None:
        """Reply to a message about this subject, or return None if it is about something else."""
        return None

    def notice(self, text: str) -> str:
        """Return a line to show before the reply to any message, or nothing."""
        return ""

    def offer(self, requester: Requester) -> str:
        """Return a question to show after the reply to any message, or nothing."""
        return ""

    def reserve(self, commands: Iterable[str], topics: Iterable[Topic]) -> None:
        """Hear about every exact command and subject, once they are all known."""


def exact(commands: Mapping[str, Command]) -> dict[str, Command]:
    """Give each command several wordings, written as "yes|yeah|yep"."""
    return {
        wording: command
        for wordings, command in commands.items()
        for wording in wordings.split("|")
    }
