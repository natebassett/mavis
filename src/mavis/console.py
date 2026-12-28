"""The typed conversation loop."""

from __future__ import annotations

import logging
from collections.abc import Callable, Hashable, Iterable
from threading import Event, Lock, Thread

logger = logging.getLogger(__name__)

EXIT_COMMANDS = frozenset({"exit", "quit", "shutdown"})


# The occurrence, what to print, and what to call once it has been printed.
Announcement = tuple[Hashable, str, Callable[[], None]]


class Announcer:
    """Prints what has become due, between one message and the next.

    ``step`` does it once, so tests need neither a thread nor any waiting.
    """

    def __init__(
        self,
        due: Callable[[], Iterable[Announcement]],
        report: Callable[[bool], None] = lambda is_working: None,
    ) -> None:
        self._due = due
        self._report = report
        self._was_working = True
        # Lines that were printed, but could not be confirmed yet.
        self._pending: dict[Hashable, Callable[[], None]] = {}

    def step(self, *, show_prompt: bool = True) -> None:
        """Print new lines and retry marking any that have already been printed."""
        error = self._show_due(show_prompt)
        if error is not None and self._was_working:
            # Tried again every second, so only the first failure goes in the log. The message is
            # left out because it could repeat what the user typed.
            logger.error("%s while showing what is due.", type(error).__name__)
        self._was_working = error is None
        self._report(self._was_working)

    def _show_due(self, show_prompt: bool) -> Exception | None:
        # The first line starts below the prompt that is already there.
        start = "\n"
        error = None
        try:
            for key, text, confirm in self._due():
                if key in self._pending:
                    continue
                try:
                    print(f"{start}MAVIS: {text}", flush=True)
                except Exception as failure:
                    error = failure
                else:
                    start = ""
                    self._pending[key] = confirm
        except Exception as failure:
            error = failure
        finally:
            if show_prompt and not start:
                try:
                    _prompt()
                except Exception as failure:
                    error = failure

        for key, confirm in list(self._pending.items()):
            try:
                confirm()
            except Exception as failure:
                error = failure
            else:
                del self._pending[key]
        return error


def run_console(respond: Callable[[str], str], announcer: Announcer | None = None) -> None:
    """Answer typed input, and show what becomes due meanwhile, until the user exits."""
    logger.info("Console started.")
    print("\nMAVIS online.\nType 'exit', 'quit', or 'shutdown' to stop MAVIS.\n")

    # Held from the moment a message arrives until its reply and the next prompt are printed, so
    # that nothing can appear in between.
    talking = Lock()
    stopped = Event()

    def announce_while_idle() -> None:
        while not stopped.wait(1):
            # If a reply is on its way, there is another chance in a second.
            if talking.acquire(blocking=False):
                try:
                    if not stopped.is_set():
                        announcer.step()
                finally:
                    talking.release()

    if announcer:
        announcer.step(show_prompt=False)
    _prompt()
    worker = Thread(target=announce_while_idle, daemon=True) if announcer else None
    if worker:
        worker.start()
    try:
        while (text := input().strip()).lower() not in EXIT_COMMANDS:
            with talking:
                if text:
                    print(f"MAVIS: {_safe_response(respond, text)}")
                _prompt()
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        stopped.set()
        # Wait for a line that is being printed, so that it is also confirmed.
        if worker:
            worker.join()
    logger.info("Console stopped.")
    print("\nMAVIS shutting down.")


def _prompt() -> None:
    print("You: ", end="", flush=True)


def _safe_response(respond: Callable[[str], str], text: str) -> str:
    """Return the reply, or an apology if it fails, so one error does not end the session."""
    try:
        return respond(text)
    except Exception as error:
        # The error message is left out because it could repeat what the user typed.
        logger.error("%s while answering.", type(error).__name__)
        return "Something went wrong. The log has the details."
