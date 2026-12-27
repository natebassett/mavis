"""Decides how Mavis answers each message."""

from __future__ import annotations

import re

from mavis.capabilities import Requester
from mavis.intent import IntentType, route
from mavis.memory import MemoryAccessError, MemoryGate

HELP = """You can say things like:
  remember that I like spicy food
  what do you know about food?
Type 'exit' to close Mavis."""

_REPLIES = {
    IntentType.GREETING: "Hello. What can I do for you?",
    IntentType.GOODBYE: "Goodbye. Type 'exit' to close me.",
    IntentType.HELP: HELP,
    IntentType.STATUS: "I am running.",
    IntentType.UNKNOWN: "I did not understand that. Say 'help' to see what I can do.",
}
_TO_REMEMBER = re.compile(
    r"\b(?:remember(?: that| this)?|note that|save this|store this)\b[\s:,-]*(.*)",
    re.IGNORECASE | re.DOTALL,
)
_TO_RECALL = re.compile(
    r"\b(?:know about|remember|recall|stored|memory)\b(?: about| that)?\b(.*)",
    re.IGNORECASE | re.DOTALL,
)


class Orchestrator:
    """Turns one message into one reply."""

    def __init__(self, memories: MemoryGate) -> None:
        self._memories = memories

    def process(self, text: str, requester: Requester) -> str:
        """Return the reply to one message from this person."""
        text = text.strip()
        if not text:
            return "I didn't catch that."
        intent = route(text)
        try:
            if intent is IntentType.REMEMBER:
                return self._remember(text, requester)
            if intent is IntentType.RECALL:
                return self._recall(_after(_TO_RECALL, text), requester)
        except MemoryAccessError as error:
            return str(error)
        return _REPLIES[intent]

    def _remember(self, text: str, requester: Requester) -> str:
        content = _after(_TO_REMEMBER, text)
        # "Remember when we met?" is a question, not something to save.
        if content.endswith("?"):
            return self._recall(content, requester)
        if not content:
            return "What should I remember? For example: remember that I like spicy food."
        if content.lower().startswith("to "):
            return "I cannot remind you to do things yet, but I can remember facts."
        if self._memories.remember(content, requester):
            return f"I will remember that: {content}"
        return "I already know that."

    def _recall(self, topic: str, requester: Requester) -> str:
        memories = self._memories.recall(topic, requester)
        if not memories:
            return f"I do not remember anything{' about that' if topic else ' yet'}."
        return "\n".join(["I remember:", *(f"  {memory.content}" for memory in memories)])


def _after(pattern: re.Pattern[str], text: str) -> str:
    """Return what follows the words that made this a memory request, as it was typed."""
    match = pattern.search(text)
    return match[1].strip() if match else ""
