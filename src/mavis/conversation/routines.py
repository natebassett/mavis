"""Teaches, starts, lists and removes routines in conversation."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from functools import partial

from mavis.actions import SafetyPolicy
from mavis.capabilities import Requester, Source
from mavis.conversation.home import Change
from mavis.conversation.just_now import JustNow
from mavis.conversation.lessons import (
    BAD_PHRASE,
    HOW_TO_TEACH,
    LessonReader,
    UnclearLessonError,
    is_phrase,
)
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic, exact
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.home import DeviceCommand, DigitalHomeError
from mavis.intent import IntentType, route
from mavis.language import (
    ONLY_ASKED,
    ActionProposal,
    PhraseProvider,
    agrees,
    clean,
    is_question,
)
from mavis.routines import Routine, RoutineStore
from mavis.when import is_only_a_time

_NOT_YOURS = "Only the owner can teach or change routines, and not by voice."
_NOTHING_TO_KEEP = (
    "There is nothing to save. Say that straight after I change something, in the words you used."
)
_BROKEN = "this no longer works, because something in it is missing or different"

_WHENEVER = r"(?:if|when|whenever|(?:the )?next time|(?:every|each|any) ?time) i (?:say|type)"
_TEACH = re.compile(rf"(?:from now on,? )?{_WHENEVER},? (?P<lesson>.+)")
_THAT = r"(?:that|this|it)"
_KEEP = re.compile(
    rf"(?:always )?do (?:{_THAT}|the same) {_WHENEVER}(?: {_THAT})?|"
    rf"{_WHENEVER} {_THAT},? (?:always )?do (?:{_THAT}|the same)"
)
# People also say the steps first, but then nothing shows where the phrase ends.
_STEPS_FIRST = re.compile(rf"(?P<steps>.+?),? {_WHENEVER}\b.*")
_REMOVE = re.compile(
    r"(?P<verb>remove|delete|forget) (?:the |my )?(?:routine (?P<a>.+)|(?P<b>.+) routine)"
)
_QUOTES = "\"“”'"
_YES_OR_NO = re.compile(r"(?:yes|yeah|yep|no|nah|nope)\b")
# Words that may answer "which one?", so a phrase needs at least one other word.
_ANSWERS = frozenset(
    "all another both either first last neither next none other percent second".split()
)


class RoutineTalk(Topic):
    """Everything someone can say about routines, and the phrases that start them."""

    about = re.compile(r"\broutines?\b")

    def __init__(
        self,
        routines: RoutineStore,
        phrases: PhraseProvider,
        policy: SafetyPolicy,
        gate: SaveGate,
        waiting: WaitingPlace,
        just_changed: JustNow[Change],
        start: Callable[[ActionProposal, Requester], str],
    ) -> None:
        """Set up the topic. ``start`` passes on the proposal to run a routine."""
        self._routines = routines
        self._phrases = phrases
        self._lessons = LessonReader(phrases)
        self._policy = policy
        self._gate = gate
        self._waiting = waiting
        self._just_changed = just_changed
        self._start = start
        self._reserved: frozenset[str] = frozenset()
        self._topics: tuple[Topic, ...] = ()
        self.commands = exact(
            {
                "routines|my routines|list routines|list my routines|show my routines|"
                "what are my routines|what routines do i have|what routines do you know": self._list
            }
        )

    def reserve(self, commands: Iterable[str], topics: Iterable[Topic]) -> None:
        """Keep every exact command and every subject from becoming a routine's phrase."""
        self._reserved = frozenset(commands)
        self._topics = tuple(topics)

    def answer(self, text: str, requester: Requester) -> str | None:
        """Start the routine with this phrase, or teach or remove one."""
        question = self._waiting.question_for(requester)
        is_answer = question is not None and question.takes_anything
        phrase = "" if is_answer else _phrase_of(text)
        routine = self._routines.find(phrase) if phrase and not self._is_taken(phrase) else None
        if routine:
            parameters = {"scene_id": routine.scene_id}
            return self._start(
                ActionProposal("home", "apply-scene", parameters, Source.ROUTINE), requester
            )
        message = clean(text)
        if _KEEP.fullmatch(message):
            return self._keep(requester)
        if match := _TEACH.fullmatch(message):
            return self._teach(match["lesson"], requester)
        match = _STEPS_FIRST.fullmatch(message)
        if match and self._lessons.is_command(match["steps"]):
            return HOW_TO_TEACH
        if match := _REMOVE.fullmatch(message):
            if is_question(text):
                return ONLY_ASKED
            return self._remove(match["verb"], match["a"] or match["b"], requester)
        return None

    def notice(self, text: str, requester: Requester) -> str:
        """Say so if a built-in meaning has taken over the phrase of a routine."""
        phrase = _phrase_of(text)
        if (
            phrase
            and self._is_taken(phrase)
            and self._routines.find(phrase)
            and not self._gate.not_for(requester)
        ):
            return f'"{phrase}" now has a built-in meaning, so your routine did not run.\n'
        return ""

    def _is_taken(self, phrase: str) -> bool:
        """Whether a phrase already means something, or could answer one of Mavis's questions."""
        return (
            phrase in self._reserved
            or agrees(phrase)
            or _YES_OR_NO.match(phrase)
            or _KEEP.fullmatch(phrase)
            or is_only_a_time(phrase)
            or route(phrase) is not IntentType.UNKNOWN
            or any(topic.about and topic.about.search(phrase) for topic in self._topics)
            or self._lessons.is_command(phrase)
            or self._phrases.is_answer(
                " ".join(word for word in phrase.split() if word not in _ANSWERS)
            )
        )

    def _teach(self, lesson: str, requester: Requester) -> str:
        if not self._policy.may_teach(requester):
            return _NOT_YOURS
        try:
            phrase, commands = self._lessons.read(lesson)
        except UnclearLessonError as error:
            return str(error)
        return self._read_back(phrase, commands, requester)

    def _keep(self, requester: Requester) -> str:
        """Make the words that a language model has just understood into a phrase."""
        if not self._policy.may_teach(requester):
            return _NOT_YOURS
        change = self._just_changed.get(requester)
        if change is None:
            return _NOTHING_TO_KEEP
        if change.action.request.source is not Source.MODEL:
            return "I already know those words, so there is nothing to save."
        phrase = clean(change.said)
        if not change.said:
            reason = "That took more than one message."
        elif not is_phrase(phrase):
            reason = BAD_PHRASE
        elif self._is_taken(phrase):
            reason = f'"{phrase}" already means something to me.'
        else:
            return self._read_back(phrase, change.commands, requester)
        return self.ask_for_phrase(change.commands, requester, reason)

    def ask_for_phrase(
        self, commands: Sequence[DeviceCommand], requester: Requester, reason: str = ""
    ) -> str:
        """Ask what to call these changes, and then go on as if they had been taught.

        ``reason`` says why the words that were used will not do.
        """
        try:
            self._routines.checked(commands)
        except DigitalHomeError as error:
            return str(error)
        question = Question(
            text=f"{reason} What should the phrase be?".lstrip(),
            asked=requester,
            words=partial(self._name, commands),
            takes_anything=True,
        )
        return self._waiting.ask(question, requester)

    def _name(
        self, commands: Sequence[DeviceCommand], text: str, requester: Requester
    ) -> str | None:
        """Use a message as the phrase, unless it is plainly something else."""
        phrase = clean(text.strip(_QUOTES))
        if "?" in text or self._lessons.is_command(phrase):
            return None
        return self._read_back(phrase, commands, requester)

    def _read_back(
        self, phrase: str, commands: Sequence[DeviceCommand], requester: Requester
    ) -> str:
        """Say what will be saved, and save it only after a "yes"."""
        if not self._policy.may_teach(requester):
            return _NOT_YOURS
        if not is_phrase(phrase):
            return BAD_PHRASE
        try:
            self._routines.checked(commands)
        except DigitalHomeError as error:
            return str(error)
        if self._is_taken(phrase):
            return f'"{phrase}" already means something to me. Please choose another phrase.'
        would = f'learn "{phrase}".'
        if refusal := self._gate.refusal(requester, would):
            return refusal

        def save() -> str:
            self._routines.save(phrase, commands, requester.known_member_id)
            return f'Saved. Say "{phrase}" to start it.'

        steps = enumerate(self._routines.describe(commands), 1)
        lines = [
            f'Whenever you say "{phrase}", I will:',
            *(f"  {number}. {step}" for number, step in steps),
            *(["This replaces what it does now."] if self._routines.find(phrase) else []),
            "Shall I save that?",
        ]
        question = Question(
            text="\n".join(lines),
            asked=requester,
            yes=lambda person: self._change(person, would, save),
            no=lambda person: "OK, I did not save that.",
        )
        return self._waiting.ask(question, requester)

    def _change(
        self, requester: Requester, would: str, act: Callable[[], str], verb: str = "save"
    ) -> str:
        """Do it if this person may. A "yes" by voice does not count for a typed lesson."""
        if not self._policy.may_teach(requester):
            return _NOT_YOURS
        return self._gate.save(requester, would, act, verb=verb)

    def _remove(self, verb: str, words: str, requester: Requester) -> str | None:
        # Checked before looking, so that a guest cannot find out which routines there are.
        if self._gate.not_for(requester):
            return None if verb == "forget" else _NOT_YOURS
        phrase = clean(words.strip(_QUOTES))
        routine = self._routines.find(phrase)
        if routine is None:
            # "Forget my morning routine" may be about a memory.
            unknown = f"I have no routine called \"{phrase}\". Say 'routines' to see them."
            return None if verb == "forget" else unknown

        def remove() -> str:
            self._routines.remove(routine)
            return f'I have removed "{phrase}".'

        return self._change(requester, f'remove "{phrase}".', remove, verb="remove")

    def _list(self, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        routines = self._routines.all()
        if not routines:
            return f"There are no routines yet. {HOW_TO_TEACH}"
        lines = [f'  "{routine.phrase}": {self._describe(routine)}' for routine in routines]
        return "\n".join(["Routines:", *lines, "Say 'remove routine ...' to remove one."])

    def _describe(self, routine: Routine) -> str:
        if self._is_taken(routine.phrase):
            return "this phrase now has a built-in meaning, so this never runs"
        try:
            scene = self._routines.scene_for(routine.scene_id)
        except DigitalHomeError:
            return _BROKEN
        return ", then ".join(self._routines.describe(scene.commands))


def _phrase_of(text: str) -> str:
    """Return a message as the phrase of a routine, or nothing. A question never is one."""
    phrase = clean(text)
    return phrase if "?" not in text and is_phrase(phrase) else ""
