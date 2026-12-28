"""Adds, searches and removes a person's own documents in conversation."""

from __future__ import annotations

import os
import re
from pathlib import Path

from mavis.capabilities import Requester
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic, exact, without_greeting
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.documents import (
    DocumentIndex,
    Found,
    PlaceTooBigError,
    SearchUnavailableError,
    find_files,
    full_path,
    is_text,
    printable,
    quoted,
)

_MINE = r"my (?:notes|documents)"
_SEARCHES = (
    rf"search (?:in )?{_MINE} for (.+)",
    rf"find (.+?) in {_MINE}",
    rf"what do {_MINE} say about (.+)",
)
_ADD = rf"(?:add (?:{_MINE}|documents|notes) from|(?P<in>search in)) (?P<path>.+)"
_REMOVE_NUMBER = r"remove (?:document|notes) (\d+)"
_REMOVE_PATH = rf"remove (?:{_MINE}|documents|notes) from (.+)"
# What tells a path from ordinary words, as in "search in the garage".
_PATH_START = re.compile(r"[\"'~/\\]|[a-z]:", re.IGNORECASE)
# Not "mavis" as well: that may be what someone is searching for.
_END = re.compile(r"(?:[\s,]+please)?[\s?.!]*$", re.IGNORECASE)
_UNAVAILABLE = "This computer's SQLite cannot search documents."
_TOO_BIG = "That is too much for me to search. Please choose a folder with fewer files."
_NO_SUCH_NUMBER = "I have no document with that number. Say 'my documents' to see them."


class DocumentTalk(Topic):
    """Everything someone can say about their own documents."""

    about = re.compile(r"\b(?:my notes|documents?)\b")

    def __init__(self, index: DocumentIndex, gate: SaveGate, waiting: WaitingPlace) -> None:
        self._index = index
        self._gate = gate
        self._waiting = waiting
        # The places each person was last shown, so a number means what they saw.
        self._shown: dict[str, tuple[int, ...]] = {}
        self.commands = exact(
            {"documents|my documents|my notes|what documents do you have": self._list}
        )

    def answer(self, text: str, requester: Requester) -> str | None:
        """Add, search or remove documents, if that is what the message asks for."""
        try:
            # Searches go first, so "search in my notes for ..." is not taken for a path.
            for pattern in _SEARCHES:
                if match := _match(pattern, text):
                    return self._search(match[1], requester)
            if match := _match(_ADD, text):
                return self._add(match["path"], requester, may_be_words=bool(match["in"]))
            if match := _match(_REMOVE_NUMBER, text):
                return self._remove_number(int(match[1]), requester)
            if match := _match(_REMOVE_PATH, text):
                return self._remove_path(match[1], requester)
        except SearchUnavailableError:
            return _UNAVAILABLE
        except PlaceTooBigError:
            return _TOO_BIG
        return None

    def _list(self, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        places = self._index.places(requester.known_member_id)
        self._shown[requester.known_member_id] = tuple(place.id for place in places)
        if not places:
            return "You have not added any documents."
        lines = [
            f"  {number}. {printable(str(place.path))} ({_count(place.files)})"
            for number, place in enumerate(places, 1)
        ]
        return "\n".join(["Your documents:", *lines])

    def _add(self, typed: str, requester: Requester, *, may_be_words: bool) -> str | None:
        path = full_path(typed)
        if path is None:
            if may_be_words and not _PATH_START.match(typed):
                return None
            return "Please give me the whole path, such as ~/notes."
        name = printable(str(path))
        would = f"keep the words of {name}"
        if reason := self._gate.refusal(requester, would):
            return reason
        self._index.check()
        if any(place.path == path for place in self._index.places(requester.known_member_id)):
            return f"You have already added {name}."
        found = find_files(path)
        if found is None:
            return f"I could not find {name}."
        folder = path.parent if path.is_file() else path
        count = sum(is_text(folder / name) for name in found)
        if not count:
            return f"I found no text or Markdown files in {name}."

        def keep(asker: Requester) -> str:
            return self._gate.save(asker, would, lambda: self._keep(asker, path))

        text = (
            f"I found {_count(count, 'text ')} in {name}. Shall I keep a copy of their words in "
            "my private index, so you can search them?"
        )
        return self._waiting.ask(Question(text=text, asked=requester, yes=keep), requester)

    def _keep(self, requester: Requester, path: Path) -> str:
        """Add a place after a yes, if it can still be read."""
        member = requester.known_member_id
        name = printable(str(path))
        if not self._index.add(member, path):
            return f"I cannot read {name} any more, so I did not add it."
        added = next(place for place in self._index.places(member) if place.path == path)
        return f"I added {_count(added.files)} from {name}."

    def _search(self, query: str, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        return _report(self._index.search(requester.known_member_id, query))

    def _remove_number(self, number: int, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        shown = self._shown.get(requester.known_member_id, ())
        place_id = shown[number - 1] if 0 < number <= len(shown) else None
        return self._ask_to_remove(place_id, requester) or _NO_SUCH_NUMBER

    def _remove_path(self, typed: str, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        # It need not exist, so that an unplugged drive's words can still be removed.
        path = full_path(typed)
        wanted = os.path.normcase(path) if path else None
        places = self._index.places(requester.known_member_id)
        place_id = next((p.id for p in places if os.path.normcase(p.path) == wanted), None)
        return self._ask_to_remove(place_id, requester) or "You have not added anything from there."

    def _ask_to_remove(self, place_id: int | None, requester: Requester) -> str | None:
        """Ask before removing one of this person's places, or return None if it is not theirs."""
        places = self._index.places(requester.known_member_id)
        place = next((p for p in places if p.id == place_id), None)
        if place is None:
            return None
        name = printable(str(place.path))
        would = f"remove {name} and its words from my index"
        if reason := self._gate.refusal(requester, would, verb="remove"):
            return reason

        def remove(asker: Requester) -> str:
            def act() -> str:
                removed = self._index.remove(asker.known_member_id, place.id)
                return f"I removed {name} from my index." if removed else "It has already gone."

            return self._gate.save(asker, would, act, verb="remove")

        text = f"Shall I {would}? Your files stay where they are."
        return self._waiting.ask(Question(text=text, asked=requester, yes=remove), requester)


def _match(pattern: str, text: str) -> re.Match[str] | None:
    """Match a whole message, without greeting or final punctuation, keeping what was typed."""
    request = _END.sub("", without_greeting(text.strip()))
    return re.fullmatch(pattern, request, re.IGNORECASE | re.DOTALL)


def _count(number: int, kind: str = "") -> str:
    return f"{number} {kind}{'file' if number == 1 else 'files'}"


def _report(found: Found) -> str:
    """Show what was found, and say which places could not be read."""
    if found.passages:
        lines = ["This is what your notes say. I have not checked it:", *quoted(found.passages)]
    else:
        lines = ["I found nothing about that in your notes."]
    lines += [f"I could not read {printable(str(path))}." for path in found.unread]
    return "\n".join(lines)
