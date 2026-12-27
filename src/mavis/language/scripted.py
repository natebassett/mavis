"""A stand-in for a language model that follows a script."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from mavis.language.contracts import ModelUnavailableError, Output, Prompt, parse_output

Line = Output | None | str | Mapping[str, Any] | Exception | Callable[[], Any]


class ScriptedProvider:
    """Answers each prompt with the next line, and keeps the prompts it was given.

    A line is an answer, raw JSON checked as a real model's would be, an error to raise, or a
    function to call, for example one that waits too long.
    """

    name = "script"

    def __init__(self, lines: Iterable[Line]) -> None:
        self._lines = iter(lines)
        self.prompts: list[Prompt] = []

    def respond(self, prompt: Prompt) -> Output | None:
        """Return the next line of the script."""
        self.prompts.append(prompt)
        try:
            line = next(self._lines)
        except StopIteration:
            raise ModelUnavailableError("The script has no more lines.") from None
        if isinstance(line, Exception):
            raise line
        if callable(line):
            line = line()
        return parse_output(line) if isinstance(line, (str, Mapping)) else line

    def problem(self) -> None:
        """A script always works."""
