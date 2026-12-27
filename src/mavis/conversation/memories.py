"""Saves and finds memories in conversation."""

from __future__ import annotations

import re

from mavis.capabilities import Requester
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic
from mavis.intent import IntentType, route
from mavis.memory import MemoryAccessError, MemoryGate

_TO_REMEMBER = re.compile(
    r"\b(?:remember(?: that| this)?|note that|save this|store this)\b[\s:,-]*(.*)",
    re.IGNORECASE | re.DOTALL,
)
_TO_RECALL = re.compile(
    r"\b(?:know about|remember|recall|stored|memory)\b(?: about| that)?\b(.*)",
    re.IGNORECASE | re.DOTALL,
)
_MOST_SHOWN = 10


class MemoryTalk(Topic):
    """Everything someone can say about their memories."""

    def __init__(self, memories: MemoryGate, gate: SaveGate) -> None:
        self._memories = memories
        self._gate = gate

    def answer(self, text: str, requester: Requester) -> str | None:
        """Save or find a memory, if that is what the message asks for."""
        intent = route(text)
        try:
            if intent is IntentType.REMEMBER:
                return self._remember(text, requester)
            if intent is IntentType.RECALL:
                return self._recall(_after(_TO_RECALL, text), requester)
        except MemoryAccessError as error:
            return str(error)
        return None

    def related_to(self, text: str, requester: Requester) -> tuple[str, ...]:
        """Return what the language model may know about a message, or nothing for a stranger."""
        try:
            found = self._memories.recall(text, requester, limit=5, by_meaning=False)
        except MemoryAccessError:
            return ()
        return tuple(memory.content for memory in found)

    def _remember(self, text: str, requester: Requester) -> str:
        content = _after(_TO_REMEMBER, text)
        # "Remember when we met?" is a question, not something to save.
        if content.endswith("?"):
            return self._recall(content, requester)
        if not content:
            return "What should I remember? For example: remember that I like spicy food."
        if content.lower().startswith("to "):
            return "I cannot remind you to do things yet, but I can remember facts."

        def save() -> str:
            if self._memories.remember(content, requester):
                return f"I will remember that: {content}"
            return "I already know that."

        return self._gate.save(requester, f"remember that: {content}", save)

    def _recall(self, topic: str, requester: Requester) -> str:
        memories = self._memories.recall(topic, requester)
        if not memories:
            return f"I do not remember anything{' about that' if topic else ' yet'}."
        lines = [f"  {memory.content}" for memory in memories[:_MOST_SHOWN]]
        if hidden := len(memories) - len(lines):
            lines.append(f"  ... and {hidden} more. Ask about something specific to see them.")
        return "\n".join(["I remember:", *lines])


def _after(pattern: re.Pattern[str], text: str) -> str:
    """Return what follows the words that made this a memory request, as it was typed."""
    match = pattern.search(text)
    return match[1].strip() if match else ""
