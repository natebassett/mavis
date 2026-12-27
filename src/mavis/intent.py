"""Works out what kind of request a message is, from whole-word keywords."""

from __future__ import annotations

import re
from enum import Enum


class IntentType(Enum):
    """The kinds of request Mavis recognises."""

    RECALL = "recall"
    REMEMBER = "remember"
    HELP = "help"
    STATUS = "status"
    GOODBYE = "goodbye"
    GREETING = "greeting"
    UNKNOWN = "unknown"


# Checked in this order: "do you remember" must win over "remember", and a request
# must win over a greeting that comes before it.
_KEYWORDS = {
    IntentType.RECALL: (
        "do you remember",
        "don't you remember",
        "what do you know about me",
        "what have you stored",
        "recall",
        "memory",
    ),
    IntentType.REMEMBER: ("remember", "note that", "save this", "store this"),
    IntentType.HELP: ("help", "what can you do", "commands", "options"),
    IntentType.STATUS: ("status", "are you online", "diagnostics"),
    IntentType.GOODBYE: ("bye", "goodbye", "see you"),
    IntentType.GREETING: (
        "hello",
        "hi",
        "hey",
        "good morning",
        "good afternoon",
        "good evening",
    ),
}

# Matches a whole keyword, unless "don't", "do not" or "never" comes straight before it.
_PATTERNS = {
    intent: re.compile(
        rf"(?<!\bdon't )(?<!\bdont )(?<!\bdo not )(?<!\bnever )\b(?:{'|'.join(keywords)})\b"
    )
    for intent, keywords in _KEYWORDS.items()
}


def route(text: str) -> IntentType:
    """Return the first intent whose keyword appears in ``text``, or UNKNOWN."""
    cleaned = " ".join(text.lower().replace("\N{RIGHT SINGLE QUOTATION MARK}", "'").split())
    return next(
        (intent for intent, pattern in _PATTERNS.items() if pattern.search(cleaned)),
        IntentType.UNKNOWN,
    )
