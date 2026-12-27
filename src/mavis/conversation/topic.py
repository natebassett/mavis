"""What every subject Mavis can talk about has in common."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping

from mavis.capabilities import Requester

Command = Callable[[Requester], str]

_GREETING = re.compile(
    r"^(?:(?:hi|hey|hello|ok|okay|mavis|please|(?:can|could|would|will) you|just|now)[ ,]+)+",
    re.IGNORECASE,
)


class Topic:
    """A subject with its own exact commands, and messages that it recognises."""

    # Whole messages, cleaned of courtesies, and what they do.
    commands: Mapping[str, Command] = {}
    # The same, for those that erase something, so a question such as "forget my name?" does not.
    erasers: Mapping[str, Command] = {}
    # Words that show a message is about this subject, so the phrase of a routine cannot use them.
    about: re.Pattern[str] | None = None

    def answer(self, text: str, requester: Requester) -> str | None:
        """Reply to a message about this subject, or return None if it is about something else."""
        return None

    def notice(self, text: str, requester: Requester) -> str:
        """Return a line to show before the reply to any message, or nothing."""
        return ""

    def offer(self, requester: Requester) -> str:
        """Return a question to show after the reply to any message, or nothing."""
        return ""

    def reserve(self, commands: Iterable[str], topics: Iterable[Topic]) -> None:
        """Hear about every exact command and subject, once they are all known."""


def without_greeting(text: str) -> str:
    """Remove the courtesies before a request, and nothing else.

    The usual cleaning lowers the case and splits hyphens, which would spoil a name or a path.
    """
    return _GREETING.sub("", text)


def exact(commands: Mapping[str, Command]) -> dict[str, Command]:
    """Give each command several wordings, written as "yes|yeah|yep"."""
    return {
        wording: command
        for wordings, command in commands.items()
        for wording in wordings.split("|")
    }
