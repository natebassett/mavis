"""Decides how Mavis answers each message."""

from __future__ import annotations


class Orchestrator:
    """Turns one message into one reply. For now it repeats the message back (issue 17)."""

    def process(self, text: str) -> str:
        """Return the reply to one message."""
        text = text.strip()
        return f"You said: {text}" if text else "I didn't catch that."
