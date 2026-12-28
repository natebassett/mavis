"""Saves, finds, corrects and forgets memories in conversation."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, tzinfo

from mavis.capabilities import IdentificationMethod, Requester
from mavis.clock import Clock
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic
from mavis.conversation.waiting import Answer, Question, WaitingPlace
from mavis.intent import IntentType, route
from mavis.language import clean
from mavis.memory import Memory, MemoryAccessError, MemoryGate
from mavis.when import UnclearTimeError, describe_day, find_end_date, to_local

_TO_REMEMBER = re.compile(
    r"\b(?:remember(?: that| this)?|note that|save this|store this)\b[\s:,-]*(.*)",
    re.IGNORECASE | re.DOTALL,
)
_TO_RECALL = re.compile(
    r"\b(?:know about|remember|recall|stored|memory)\b(?: about| that)?\b(.*)",
    re.IGNORECASE | re.DOTALL,
)
_NUMBER = r"(?:(?:memory|number|no\.?|#) ?)*(\d{1,4})"
# Read from the message as it was typed, because the new words are saved that way.
_TO_CORRECT = re.compile(
    r"\s*(?:(?:hey|ok|okay|mavis|please|(?:can|could) you)[ ,]+)*"
    rf"(?:correct|change|update|edit) {_NUMBER}(?: to\b|:|,)[\s:]*(.+)",
    re.IGNORECASE | re.DOTALL,
)
# These are read from the message without its courtesies.
_TO_FORGET_NUMBER = re.compile(rf"(?:forget|(?:delete|erase|remove)(?= memory\b)) {_NUMBER}")
_TO_FORGET_ALL = re.compile(r"forget (?:everything|all)\b.*")
_TO_FORGET = re.compile(r"forget (?:(that|about|what .+? about) )?(.+)")

_MOST_SHOWN = 10
_GONE = "That memory has changed or gone since I showed it to you, so I left everything as it is."


class MemoryTalk(Topic):
    """Everything someone can say about their memories."""

    about = re.compile(r"\b(?:forget|correct|know about|(?:change|update|edit) (?:number )?\d+)\b")

    def __init__(
        self,
        memories: MemoryGate,
        gate: SaveGate,
        waiting: WaitingPlace,
        *,
        clock: Clock,
        zone: tzinfo | None = None,
    ) -> None:
        self._memories = memories
        self._gate = gate
        self._waiting = waiting
        self._clock = clock
        self._zone = zone
        # The list each person saw last, so that a number means what they were looking at.
        self._shown: dict[str | None, Sequence[Memory]] = {}

    def answer(self, text: str, requester: Requester) -> str | None:
        """Save, find, correct or forget a memory, if that is what the message asks for."""
        try:
            if match := _TO_CORRECT.fullmatch(text):
                return self._correct(int(match[1]), match[2].strip(), requester)
            message = clean(text)
            if match := _TO_FORGET_NUMBER.fullmatch(message):
                return self._forget(int(match[1]), requester)
            if _TO_FORGET_ALL.fullmatch(message):
                return self._list("", requester, "I forget one thing at a time.")
            if match := _TO_FORGET.fullmatch(message):
                return self._forget_about(match[2], requester, is_sure=match[1] is not None)

            intent = route(text)
            if intent is IntentType.REMEMBER:
                return self._remember(text, requester)
            if intent is IntentType.RECALL:
                return self._list(_after(_TO_RECALL, text), requester)
        except (MemoryAccessError, UnclearTimeError) as error:
            return str(error)
        return None

    def related_to(self, text: str, requester: Requester) -> tuple[str, ...]:
        """Return what the language model may know about a message, or nothing for a stranger."""
        try:
            found = self._memories.recall(text, requester, limit=5, by_meaning=False)
        except MemoryAccessError:
            return ()
        return tuple(memory.content for memory in found)

    # Saving and finding

    def _remember(self, text: str, requester: Requester) -> str:
        content = _after(_TO_REMEMBER, text)
        # "Remember when we met?" is a question, not something to save.
        if content.endswith("?"):
            return self._list(content, requester)
        if content.lower().startswith("to "):
            return f"I can remind you if you say when, for example: remind me {content} at 7pm."
        ends_on, content = find_end_date(content, self._today()) or (None, content)
        if not content:
            return "What should I remember? For example: remember that I like spicy food."
        until = f" {self._until(ends_on)}" if ends_on else ""
        promise = f"remember that{until}: {content}"

        def save() -> str:
            if self._memories.remember(content, requester, ends_on=ends_on):
                return f"I will {promise}"
            return "I already know that."

        return self._gate.save(requester, promise, save)

    def _list(self, topic: str, requester: Requester, note: str = "") -> str:
        """Show what is known about a topic, with numbers to correct or forget."""
        memories = self._memories.recall(topic, requester)
        if not memories:
            return f"I do not remember anything{' about that' if topic else ' yet'}."
        shown = self._shown[requester.known_member_id] = memories[:_MOST_SHOWN]
        lines = [f"  {number}. {self._describe(memory)}" for number, memory in enumerate(shown, 1)]
        if hidden := len(memories) - len(shown):
            lines.append(f"  ... and {hidden} more. Ask about something specific to see them.")
        if note:
            lines.append(f"{note} Say 'forget' and a number, for example: forget 1.")
        return "\n".join(["I remember:", *lines])

    # Correcting and forgetting

    def _correct(self, number: int, content: str, requester: Requester) -> str:
        memory = self._find(number, requester)
        if isinstance(memory, str):
            return memory
        ends_on, content = find_end_date(content, self._today()) or (memory.ends_on, content)
        if not content:
            return "What should I remember instead?"
        said = content.casefold()
        others = (other for other in self._memories.recall("", requester) if other != memory)
        if any(other.content.casefold() == said for other in others):
            return "I already know that, so I left everything as it is."
        until = f" ({self._until(ends_on)})" if ends_on else ""

        def correct(requester: Requester) -> str:
            if self._memories.correct(memory, content, requester, ends_on=ends_on):
                return f"I have changed that to: {content}{until}"
            return _GONE

        change = f"change: {memory.content}\n  to: {content}{until}"
        return self._ask(change, "change", correct, requester)

    def _forget_about(self, topic: str, requester: Requester, *, is_sure: bool) -> str | None:
        """Forget by words. Unless it is sure to be about memories, only if something matches."""
        found = self._memories.recall(topic, requester, by_meaning=False)
        if len(found) == 1:
            return self._ask_to_forget(found[0], requester)
        if not found and not is_sure:
            return None
        return self._list(topic, requester, "Which one should I forget?")

    def _forget(self, number: int, requester: Requester) -> str:
        memory = self._find(number, requester)
        return memory if isinstance(memory, str) else self._ask_to_forget(memory, requester)

    def _ask_to_forget(self, memory: Memory, requester: Requester) -> str:
        def forget(requester: Requester) -> str:
            return "I have forgotten that." if self._memories.forget(memory, requester) else _GONE

        return self._ask(f"forget: {memory.content}", "forget", forget, requester)

    def _find(self, number: int, requester: Requester) -> Memory | str:
        """Return the memory with this number, or why there is none to change."""
        known = self._memories.recall("", requester)
        shown = self._shown.get(requester.known_member_id)
        if not shown:
            return "Please ask for the list first, for example: what do you know about me?"
        if not 1 <= number <= len(shown):
            return f"There is no number {number} in the list I showed you."
        return memory if (memory := shown[number - 1]) in known else _GONE

    def _ask(self, would: str, verb: str, act: Answer, requester: Requester) -> str:
        """Ask before erasing anything, and check everything again when the answer comes."""
        if refusal := self._gate.refusal(requester, would, verb=verb):
            return refusal
        question = Question(
            text=f"This would {would}\nShall I go ahead?",
            asked=requester,
            yes=lambda answerer: self._gate.save(answerer, would, lambda: act(answerer), verb=verb),
            no=lambda answerer: "OK, I kept that memory as it is.",
        )
        return self._waiting.ask(question, requester)

    # Wording

    def _describe(self, memory: Memory) -> str:
        """Return a memory with where it came from: "I like tea (you told me today)"."""
        is_known = memory.source is not IdentificationMethod.UNKNOWN
        notes = [f"{'you told me' if is_known else 'saved'} {self._day_of(memory.created_at)}"]
        if memory.updated_at != memory.created_at:
            notes.append(f"changed {self._day_of(memory.updated_at)}")
        if memory.ends_on:
            notes.append(self._until(memory.ends_on))
        return f"{memory.content} ({', '.join(notes)})"

    def _until(self, day: date) -> str:
        return f"until the end of {describe_day(day, self._today()).removeprefix('on ')}"

    def _day_of(self, moment: datetime) -> str:
        return describe_day(to_local(moment, self._zone).date(), self._today())

    def _today(self) -> date:
        return to_local(self._clock(), self._zone).date()


def _after(pattern: re.Pattern[str], text: str) -> str:
    """Return what follows the words that made this a memory request, as it was typed."""
    match = pattern.search(text)
    return match[1].strip() if match else ""
