"""The typed conversation loop."""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable

logger = logging.getLogger(__name__)

EXIT_COMMANDS = frozenset({"exit", "quit", "shutdown"})


def run_console(respond: Callable[[str], str]) -> None:
    """Answer typed input with ``respond`` until an exit command, Ctrl+C or end of input."""
    logger.info("Console started.")
    print("\nMAVIS online.\nType 'exit', 'quit', or 'shutdown' to stop MAVIS.\n")

    try:
        while (text := input("You: ").strip()).lower() not in EXIT_COMMANDS:
            if text:
                print(f"MAVIS: {_safe_response(respond, text)}")
    except (EOFError, KeyboardInterrupt):
        pass

    logger.info("Console stopped.")
    print("\nMAVIS shutting down.")


def _safe_response(respond: Callable[[str], str], text: str) -> str:
    """Return the reply, or an apology if it fails, so one error does not end the session."""
    try:
        return respond(text)
    except Exception as error:
        # The error message is left out because it could repeat what the user typed.
        location = "".join(traceback.format_tb(error.__traceback__))
        logger.error("%s while answering:\n%s", type(error).__name__, location)
        return "Something went wrong. The log has the details."
