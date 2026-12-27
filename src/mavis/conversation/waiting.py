"""The one place where something can wait for an answer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from mavis.actions import APPROVAL_LIFETIME
from mavis.capabilities import Requester
from mavis.clock import Clock

Answer = Callable[[Requester], str]


def _never_mind(requester: Requester) -> str:
    return "OK, never mind."


@dataclass(frozen=True, slots=True, kw_only=True)
class Question:
    """Something Mavis asked one person, and what each kind of answer does.

    A question with ``yes`` can be answered with a plain "yes". One without it needs ``words``,
    which returns None for a message that is not an answer.
    """

    text: str
    asked: Requester
    yes: Answer | None = None
    no: Answer = _never_mind
    words: Callable[[str, Requester], str | None] | None = None
    # What happens if the conversation moves on without an answer. None means the same as a "no".
    moved_on: Answer | None = None
    # Anyone who lives here may answer. Only for approving an action.
    is_shared: bool = False
    # Mavis brought it up, so "stop" is about Mavis itself and not about this question.
    is_offer: bool = False
    # None means the usual time from now.
    answer_by: datetime | None = None


class WaitingPlace:
    """Holds at most one question, so a "yes" always belongs to the one that was shown last."""

    def __init__(self, clock: Clock, may_see_shared: Callable[[Requester], bool]) -> None:
        self._clock = clock
        self._may_see_shared = may_see_shared
        self._question: Question | None = None
        self._answer_by: datetime | None = None
        self._dropped: set[str] = set()

    def ask(self, question: Question, requester: Requester) -> str:
        """Put a question in place of any earlier one, and return what to show."""
        notice = self.move_on(requester)
        self._question = question
        self._answer_by = question.answer_by or self._clock() + APPROVAL_LIFETIME
        return notice + question.text

    def question_for(self, requester: Requester) -> Question | None:
        """Return the open question if this person may know about it and answer it."""
        question = self._open_question()
        if question is None:
            return None
        if question.is_shared:
            return question if self._may_see_shared(requester) else None
        was_asked = question.asked.known_member_id == requester.known_member_id
        return question if was_asked else None

    @property
    def is_empty(self) -> bool:
        """Whether nobody has a question to answer."""
        return self._open_question() is None

    def close(self) -> None:
        """Take the question away, because it is being answered."""
        self._question = None

    def take_dropped(self, requester: Requester) -> bool:
        """Clear and report whether someone else dropped this person's question."""
        member = requester.known_member_id
        if member not in self._dropped:
            return False
        self._dropped.remove(member)
        return True

    def move_on(self, requester: Requester) -> str:
        """Drop the question because the conversation has moved on, and return a line saying so."""
        question = self._open_question()
        self.close()
        if question is None:
            return ""
        member = question.asked.known_member_id
        is_theirs = member == requester.known_member_id
        if member is not None and not is_theirs:
            self._dropped.add(member)
        may_know = self._may_see_shared(requester) if question.is_shared else is_theirs
        message = (question.moved_on or question.no)(requester)
        # Without a "yes", nothing was about to happen, so there is nothing to report.
        if question.yes is None or not message:
            return ""
        if may_know:
            return f"{message}\n"
        return "I have cancelled an earlier request.\n" if question.is_shared else ""

    def _open_question(self) -> Question | None:
        if self._question is not None and self._clock() >= self._answer_by:
            self.close()
        return self._question
