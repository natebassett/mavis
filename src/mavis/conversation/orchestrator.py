"""Decides which part of Mavis answers each message."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from functools import partial

from mavis.actions import ActionNotWaitingError, ActionService
from mavis.capabilities import Requester
from mavis.conversation.home import HomeTalk
from mavis.conversation.just_now import Turns
from mavis.conversation.records import RecordTalk
from mavis.conversation.reminders import ReminderTalk
from mavis.conversation.topic import Topic, exact
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.intent import IntentType, route
from mavis.language import ModelError, agrees, clean
from mavis.reminders import Reminder

logger = logging.getLogger(__name__)

HELP = """You can say things like:
  turn on the kitchen light         dim the lamp to 30
  is the door locked?               movie time
  remember that I like tea          what do you know about tea?
  forget 1, correct 1 to ...        change what I remember
  remind me at 8pm to call Rosa     call me Sam
  when I say film night, dim the lamp to 20 and turn off the kitchen light
  reminders, routines, preferences  what I keep for you
  learn my habits                   notice what could be a routine
  add my notes from ~/notes         search my notes for boiler
When I ask first, answer 'yes' or 'no'.
  why, history, waiting             what I did, and what needs an answer
  status                            whether everything is working
  dry run on, dry run off           practise without changing anything
  emergency stop, resume            block every change, then allow them again
Type 'exit' to close Mavis."""

_REPLIES = {
    IntentType.GREETING: "Hello{name}. What can I do for you?",
    IntentType.GOODBYE: "Goodbye. Type 'exit' to close me.",
    IntentType.HELP: HELP,
}
_NOT_UNDERSTOOD = "I did not understand that. Say 'help' to see what I can do."
_YES_OR_NO = "I did not understand that. Please say 'yes' or 'no'."
_NOTHING_WAITING = "Nothing is waiting for a yes. I only wait two minutes, so please ask me again."
_MODEL_FAILED = "I could not work that out, so nothing was changed. Say 'help' for what I can do."

# A question, or a polite form of one: "yes?" or "can you confirm".
_ASKS = re.compile(r"\?|\b(?:can|could|will|would) you\b", re.IGNORECASE)
_BEGINS_WITH_YES = re.compile(r"(?:yes|yeah|yep)\b")
_LONGEST_MESSAGE = 2000


class Orchestrator:
    """One conversation: exact commands first, then each topic, then the home."""

    def __init__(
        self,
        actions: ActionService,
        waiting: WaitingPlace,
        turns: Turns,
        home: HomeTalk,
        records: RecordTalk,
        reminders: ReminderTalk,
        topics: Sequence[Topic],
        *,
        name_of: Callable[[Requester], str | None],
        upkeep: Callable[[], None],
    ) -> None:
        self._actions = actions
        self._waiting = waiting
        self._turns = turns
        self._home = home
        self._records = records
        self._reminders = reminders
        self._topics = (reminders, *topics)
        self._upkeep = upkeep
        self._name_of = name_of

        # Exact phrases, so that no model decides what counts as a "yes" or a "stop".
        self._commands = exact(
            {
                "no|n|nope|no don't|don't|don't do it": self._cancel,
                "cancel|cancel it|cancel that": self._cancel_that,
                "never mind|nevermind|forget it|forget about it": self._cancel,
                "stop": self._stop_or_cancel,
                "emergency stop|stop everything|stop all": self._stop,
                "dry run|dry run on|start dry run|turn on dry run": self._start_dry_run,
            }
        )
        for topic in (records, *self._topics):
            self._commands.update(topic.commands)
        # These let Mavis do more, so a question such as "yes?" does not count.
        self._permissions = exact(
            {
                "yes|y|yeah|yep|yes do it|yes go ahead|go ahead|do it|confirm|approve": self._yes,
                "resume|end emergency stop|stop emergency stop": self._resume,
                "dry run off|end dry run|stop dry run|turn off dry run": self._end_dry_run,
            }
        )

        for topic in self._topics:
            topic.reserve([*self._commands, *self._permissions], self._topics)

    def process(self, text: str, requester: Requester) -> str:
        """Return the reply to one message from this person."""
        # Half of a broken character cannot be saved or printed, so it becomes a "?".
        text = text.encode("utf-8", "replace").decode("utf-8").strip()
        was_dropped = self._waiting.take_dropped(requester)
        if not text:
            return "I didn't catch that."
        self._turns.begin(requester)
        if len(text) > _LONGEST_MESSAGE:
            return f"That is too long for me. Please use at most {_LONGEST_MESSAGE} characters."
        self._upkeep()
        try:
            notices = "".join(topic.notice(text) for topic in self._topics)
            reply = notices + self._reply(text, requester, was_dropped=was_dropped)
        except ActionNotWaitingError:
            # The two minutes ran out while this message was being handled.
            return _NOTHING_WAITING

        for topic in self._topics:
            if offer := topic.offer(requester):
                return f"{reply}\n{offer}"
        # Ask again after talking about anything else, so a "yes" answers the last thing asked.
        question = self._waiting.question_for(requester)
        if question is None or question.yes is None or question.text in reply:
            return reply
        return f"{reply}\n{question.text}"

    def announcements(self, requester: Requester) -> list[tuple[Reminder, str, Callable[[], None]]]:
        """Return each reminder that is due for this person, its line, and what to call once shown.

        There are none while a question is open, or an answer could look like it was meant for
        the line instead.
        """
        self._upkeep()
        due = self._reminders.due(requester)
        if not self._waiting.is_empty:
            return []
        return [(item, line, partial(self._reminders.shown, requester, item)) for line, item in due]

    def report_announcements(self, is_working: bool) -> None:
        """Note whether the last attempt to show what was due worked, for ``status``."""
        self._reminders.is_working = is_working

    def _reply(self, text: str, requester: Requester, *, was_dropped: bool) -> str:
        # Looking closes and records any action that nobody approved in time.
        self._actions.waiting()
        question = self._waiting.question_for(requester)
        message = clean(text)
        if command := self._commands.get(message):
            return command(requester)
        permission = None if _ASKS.search(text) else self._permissions.get(message)
        if permission == self._yes and was_dropped:
            return "Your earlier question was dropped, because someone else asked for something."
        # A "yes" may also be an answer in words, to a question from the language provider.
        is_words = permission == self._yes and question and question.yes is None
        if permission and not is_words:
            return permission(requester)

        for topic in self._topics:
            if (reply := topic.answer(text, requester)) is not None:
                return reply
        if question and question.yes and (agrees(text) or _BEGINS_WITH_YES.match(message)):
            # "Sure" is too loose to approve something risky, but it is not a new subject either.
            return _YES_OR_NO
        return self._converse(text, requester, question)

    def _converse(self, text: str, requester: Requester, question: Question | None) -> str:
        """Try the message as an answer, then as something about the home, then as small talk."""
        not_understood = _NOT_UNDERSTOOD
        try:
            if question and question.words and (reply := question.words(text, requester)):
                return reply
            if (reply := self._home.converse(text, requester)) is not None:
                return reply
        except ModelError as error:
            # The message is left out because it could repeat what the user typed.
            logger.warning("%s from the language model.", type(error).__name__)
            not_understood = _MODEL_FAILED

        intent = route(text)
        if intent is IntentType.STATUS:
            return self._records.status(requester)
        if intent in _REPLIES:
            name = self._name_of(requester)
            return _REPLIES[intent].replace("{name}", f", {name}" if name else "")
        if question is None:
            return not_understood
        if question.yes:
            return _YES_OR_NO
        return f"I did not understand that. {question.text} Say 'cancel' to drop it."

    # Exact commands

    def _yes(self, requester: Requester) -> str:
        question = self._waiting.question_for(requester)
        if question is None:
            return _NOTHING_WAITING
        self._waiting.close()
        return question.yes(requester)

    def _cancel(self, requester: Requester) -> str:
        question = self._waiting.question_for(requester)
        if question is None:
            return "There is nothing to cancel."
        self._waiting.close()
        return question.no(requester)

    def _cancel_that(self, requester: Requester) -> str:
        """Drop the open question, or else the reminder that was just made."""
        if not self._waiting.is_empty:
            return self._cancel(requester)
        return self._reminders.cancel_that(requester) or "There is nothing to cancel."

    def _stop_or_cancel(self, requester: Requester) -> str:
        question = self._waiting.question_for(requester)
        is_about_question = question is not None and not question.is_offer
        return self._cancel(requester) if is_about_question else self._stop(requester)

    def _stop(self, requester: Requester) -> str:
        # The action service cancels and records any action that is waiting.
        self._waiting.close()
        return self._actions.stop(requester).message

    def _resume(self, requester: Requester) -> str:
        return self._actions.resume(requester).message

    def _start_dry_run(self, requester: Requester) -> str:
        return self._actions.set_dry_run(True, requester).message

    def _end_dry_run(self, requester: Requester) -> str:
        return self._actions.set_dry_run(False, requester).message
