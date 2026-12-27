"""Reads "film night, dim the lamp to 20 and turn off the kitchen light" as a phrase and steps."""

from __future__ import annotations

import re
from contextlib import suppress

from mavis.home import DeviceCommand
from mavis.language import (
    ActionProposal,
    Clarification,
    PhraseProvider,
    Prompt,
    clean,
    split_commands,
)

HOW_TO_TEACH = (
    "To teach me a routine, say the phrase, a comma and then each step, like 'when I say film "
    "night, dim the lamp to 20 and turn off the kitchen light'."
)
_BAD_PHRASE = "A phrase can be one to six words, with only letters, numbers and apostrophes."
_WHERE_IT_ENDS = "I am not sure where the phrase ends. Please put it in quotes."
_AGAIN = "Please teach me the whole routine again."
_MOST_WORDS = 6
_LONGEST_PHRASE = 60

_QUOTED = re.compile(r"[\"“'‘](?P<phrase>.+?)[\"”'],? (?P<steps>.+)")
_JOINER = re.compile(r"(?:and then|and|then),? ")

Lesson = tuple[str, tuple[DeviceCommand, ...]]


class UnclearLessonError(ValueError):
    """A lesson that cannot be read in exactly one way. The message is the reply."""


def is_phrase(phrase: str) -> bool:
    """Whether a cleaned message has the form that the phrase of a routine must have."""
    words = phrase.split()
    return (
        1 <= len(words) <= _MOST_WORDS
        and len(phrase) <= _LONGEST_PHRASE
        and all(word.replace("'", "").isalnum() for word in words)
        and words[-1] not in {"and", "then"}
    )


class LessonReader:
    """Reads lessons with the fixed phrases only, so that one always means the same."""

    def __init__(self, phrases: PhraseProvider) -> None:
        self._phrases = phrases

    def read(self, lesson: str) -> Lesson:
        """Return the phrase and what each step does.

        Args:
            lesson: What was said after "when I say", cleaned.

        Raises:
            UnclearLessonError: Something is unclear, or it can be read in more than one way.
        """
        if quoted := _QUOTED.fullmatch(lesson):
            return self._split(quoted["phrase"], quoted["steps"])
        words = lesson.split()
        readings = {}
        # Without quotes, the phrase may end after any of the first words.
        for end in range(1, min(len(words), _MOST_WORDS + 1)):
            with suppress(UnclearLessonError):
                phrase, steps = self._split(" ".join(words[:end]), " ".join(words[end:]))
                if not self._ends_in_command(phrase):
                    readings[phrase] = steps
        if len(readings) > 1:
            raise UnclearLessonError(_WHERE_IT_ENDS)
        if readings:
            return readings.popitem()
        phrase, comma, steps = lesson.partition(", ")
        if not comma:
            raise UnclearLessonError(HOW_TO_TEACH)
        # The comma shows what was meant, so this can say which part is unclear.
        self._split(phrase, steps)
        raise UnclearLessonError(_WHERE_IT_ENDS)

    def is_command(self, message: str) -> bool:
        """Whether the fixed phrases have any answer to a message."""
        return self._phrases.respond(Prompt(message)) is not None

    def _ends_in_command(self, phrase: str) -> bool:
        """Whether a step has run into the phrase, as in "film night turn off the lamp"."""
        words = phrase.split()
        return any(self.is_command(" ".join(words[start:])) for start in range(1, len(words)))

    def _split(self, phrase: str, steps: str) -> Lesson:
        phrase = clean(phrase)
        if not is_phrase(phrase):
            raise UnclearLessonError(_BAD_PHRASE)
        commands: list[DeviceCommand] = []
        if joiner := _JOINER.match(steps):
            steps = steps[joiner.end() :]
        for step in split_commands(steps):
            commands.append(self._read_step(step, commands[-1].device_id if commands else ""))
        return phrase, tuple(commands)

    def _read_step(self, step: str, it: str) -> DeviceCommand:
        """Return the one change a step makes. ``it`` is the device of the step before."""
        output = self._phrases.respond(Prompt(step, it=it))
        if output is None:
            raise UnclearLessonError(f'I do not understand "{step}". {_AGAIN}')
        if not isinstance(output, ActionProposal):
            reason = output.question if isinstance(output, Clarification) else output.text
            raise UnclearLessonError(f'I cannot use "{step}". {reason} {_AGAIN}')
        if output.action == "apply-scene":
            raise UnclearLessonError(f"A routine cannot start another one. {_AGAIN}")
        if output.action == "read-state":
            raise UnclearLessonError(f'"{step}" does not change anything. {_AGAIN}')
        parameters = dict(output.parameters)
        return DeviceCommand(parameters.pop("device_id"), output.action, parameters)
