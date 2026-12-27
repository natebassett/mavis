"""The conversation: turns each message into an answer, a question or a safe action."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from mavis.actions import (
    APPROVAL_LIFETIME,
    Action,
    ActionNotWaitingError,
    ActionService,
    AuditTrail,
    SafetyPolicy,
    Stage,
)
from mavis.capabilities import Requester
from mavis.clock import Clock, system_clock
from mavis.diagnostics import Diagnostics
from mavis.intent import IntentType, route
from mavis.language import (
    ActionProposal,
    Clarification,
    ModelError,
    ModelProvider,
    Prompt,
    agrees,
    clean,
    consult,
)
from mavis.memory import MemoryAccessError, MemoryGate

logger = logging.getLogger(__name__)

HELP = """You can say things like:
  turn on the kitchen light         dim the lamp to 30
  is the door locked?               movie time
  remember that I like tea          what do you know about tea?
When I ask first, answer 'yes' or 'no'.
  why, history, waiting             what I did, and what needs an answer
  status                            whether everything is working
  dry run on, dry run off           practise without changing anything
  emergency stop, resume            block every change, then allow them again
Type 'exit' to close Mavis."""

_REPLIES = {
    IntentType.GREETING: "Hello. What can I do for you?",
    IntentType.GOODBYE: "Goodbye. Type 'exit' to close me.",
    IntentType.HELP: HELP,
}
_NOT_UNDERSTOOD = "I did not understand that. Say 'help' to see what I can do."
_YES_OR_NO = "I did not understand that. Please say 'yes' or 'no'."
_NOTHING_WAITING = "Nothing is waiting for a yes. I only wait two minutes, so please ask me again."
_MODEL_FAILED = "I could not work that out, so nothing was changed. Say 'help' for what I can do."

_TO_REMEMBER = re.compile(
    r"\b(?:remember(?: that| this)?|note that|save this|store this)\b[\s:,-]*(.*)",
    re.IGNORECASE | re.DOTALL,
)
_TO_RECALL = re.compile(
    r"\b(?:know about|remember|recall|stored|memory)\b(?: about| that)?\b(.*)",
    re.IGNORECASE | re.DOTALL,
)
# A question, or a polite form of one: "yes?" or "can you confirm".
_ASKS = re.compile(r"\?|\b(?:can|could|will|would) you\b", re.IGNORECASE)
_BEGINS_WITH_YES = re.compile(r"(?:yes|yeah|yep)\b")
_LONGEST_MESSAGE = 2000
_MOST_SHOWN = 10
# Enough to finish any question, without carrying an old conversation along.
_LONGEST_EXCHANGE = 5


@dataclass(frozen=True, slots=True)
class _Question:
    """Something Mavis asked, who was asked, and the messages that led to it."""

    text: str
    asked: Requester
    earlier: tuple[str, ...]
    expires: datetime


class Orchestrator:
    """One conversation. At most one thing in it waits for an answer: a question or an action."""

    def __init__(
        self,
        actions: ActionService,
        policy: SafetyPolicy,
        audit: AuditTrail,
        memories: MemoryGate,
        provider: ModelProvider,
        diagnostics: Diagnostics,
        *,
        clock: Clock = system_clock,
        model_timeout_seconds: float = 30,
    ) -> None:
        self._actions = actions
        self._policy = policy
        self._audit = audit
        self._memories = memories
        self._provider = provider
        self._diagnostics = diagnostics
        self._clock = clock
        self._model_timeout = model_timeout_seconds
        self._question: _Question | None = None
        self._waiting_id: str | None = None

        # Exact phrases, so that no model decides what counts as a "yes" or a "stop".
        self._commands: dict[str, Callable[[Requester], str]] = {}
        for phrases, command in (
            ("no|n|nope|no don't|don't|don't do it|cancel|cancel it|cancel that", self._cancel),
            ("never mind|nevermind|forget it", self._cancel),
            ("stop", self._stop_or_cancel),
            ("emergency stop|stop everything|stop all", self._stop),
            ("dry run|dry run on|start dry run|turn on dry run", self._start_dry_run),
            ("why|why did you do that|why not|explain|what happened|what did you do", self._why),
            ("history|show history|what have you done", self._history),
            ("waiting|pending|what is waiting|what's waiting", self._waiting),
            ("status|system status|diagnostics|health|are you online|are you ok", self._status),
        ):
            self._commands.update(dict.fromkeys(phrases.split("|"), command))
        # These let Mavis do more, so a question such as "yes?" does not count.
        self._permissions: dict[str, Callable[[Requester], str]] = {}
        for phrases, command in (
            ("yes|y|yeah|yep|yes do it|yes go ahead|go ahead|do it|confirm|approve", self._approve),
            ("resume|end emergency stop|stop emergency stop", self._resume),
            ("dry run off|end dry run|stop dry run|turn off dry run", self._end_dry_run),
        ):
            self._permissions.update(dict.fromkeys(phrases.split("|"), command))

    def process(self, text: str, requester: Requester) -> str:
        """Return the reply to one message from this person."""
        # Half of a broken character cannot be saved or printed, so it becomes a "?".
        text = text.encode("utf-8", "replace").decode("utf-8").strip()
        if not text:
            return "I didn't catch that."
        if len(text) > _LONGEST_MESSAGE:
            return f"That is too long for me. Please use at most {_LONGEST_MESSAGE} characters."
        try:
            reply = self._reply(text, requester)
        except ActionNotWaitingError:
            # The two minutes ran out while this message was being handled.
            return _NOTHING_WAITING

        # Ask again after talking about anything else, so a "yes" answers the last thing asked.
        action = self._waiting_for(requester)
        return reply if action is None or action.message in reply else f"{reply}\n{action.message}"

    def _reply(self, text: str, requester: Requester) -> str:
        """Choose who answers: an exact command, the memories or the language provider."""
        # Looking also closes anything that has waited too long.
        waiting = self._waiting_for(requester)
        message = clean(text)
        if command := self._commands.get(message):
            return command(requester)
        permission = None if _ASKS.search(text) else self._permissions.get(message)
        # Without an action to approve, a "yes" may be the answer to the provider's question.
        is_yes = permission == self._approve
        answers_provider = is_yes and not waiting and self._question_for(requester)
        if permission and not answers_provider:
            return permission(requester)

        intent = route(text)
        try:
            if intent is IntentType.REMEMBER:
                return self._remember(text, requester)
            if intent is IntentType.RECALL:
                return self._recall(_after(_TO_RECALL, text), requester)
        except MemoryAccessError as error:
            return str(error)
        return self._converse(text, intent, requester)

    # Understanding a message, and acting on it

    def _converse(self, text: str, intent: IntentType, requester: Requester) -> str:
        """Ask the provider what a message means, and fall back to the built-in replies."""
        if self._waiting_for(requester) and (agrees(text) or _BEGINS_WITH_YES.match(clean(text))):
            # "Sure" is too loose to approve something risky, but it is not a new subject either.
            return _YES_OR_NO
        question = self._question_for(requester)
        earlier = question.earlier if question else ()
        asked = question.text if question else ""
        prompt = Prompt(text, earlier, self._related_memories(text, requester), asked)
        not_understood = _NOT_UNDERSTOOD
        try:
            output = consult(self._provider, prompt, self._model_timeout)
        except ModelError as error:
            # The message is left out because it could repeat what the user typed.
            logger.warning("%s from the language model.", type(error).__name__)
            output, not_understood = None, _MODEL_FAILED

        if output is None:
            if intent is IntentType.STATUS:
                return self._status(requester)
            if intent in _REPLIES:
                return _REPLIES[intent]
            if question:
                return f"I did not understand that. {question.text} Say 'cancel' to drop it."
            if self._waiting_for(requester):
                return _YES_OR_NO
            return not_understood

        # The conversation has moved on, so a later "yes" must not approve the earlier action.
        notice = self._cancel_earlier(requester)
        self._question = None
        if isinstance(output, Clarification):
            earlier = (*earlier, text)[-_LONGEST_EXCHANGE:]
            expires = self._clock() + APPROVAL_LIFETIME
            self._question = _Question(output.question, requester, earlier, expires)
            return notice + output.question
        if isinstance(output, ActionProposal):
            return notice + self._submit(output, requester)
        return notice + output.text

    def _submit(self, proposal: ActionProposal, requester: Requester) -> str:
        """Pass on a proposal. Only the action service decides whether it happens."""
        action = self._actions.submit(
            proposal.capability, proposal.action, proposal.parameters, requester
        )
        if action.stage is Stage.WAITING:
            self._waiting_id = action.request.request_id
        return action.message

    def _related_memories(self, text: str, requester: Requester) -> tuple[str, ...]:
        """Return what the provider may know about this message, or nothing for other people."""
        try:
            found = self._memories.recall(text, requester, limit=5, by_meaning=False)
        except MemoryAccessError:
            return ()
        return tuple(memory.content for memory in found)

    # What is waiting for an answer

    def _waiting_for(self, requester: Requester) -> Action | None:
        """Return the action waiting for approval, unless this person may not know about it."""
        action = self._waiting_action()
        return action if self._policy.may_see_records(requester) else None

    def _waiting_action(self) -> Action | None:
        waiting = self._actions.waiting()
        return next((a for a in waiting if a.request.request_id == self._waiting_id), None)

    def _question_for(self, requester: Requester) -> _Question | None:
        """Return the open question, if this is the person who was asked and it is still recent."""
        question = self._question
        if question is None or self._clock() >= question.expires:
            return None
        is_asked = question.asked.known_member_id == requester.known_member_id
        return question if is_asked else None

    def _cancel_earlier(self, requester: Requester) -> str:
        """Cancel a waiting action, and return a line that says so."""
        action = self._waiting_action()
        if action is None:
            return ""
        message = self._actions.cancel(action.request.request_id, requester).message
        if not self._policy.may_see_records(requester):
            message = "I have cancelled an earlier request."
        return f"{message}\n"

    # Exact commands

    def _approve(self, requester: Requester) -> str:
        action = self._waiting_for(requester)
        if action is None:
            return _NOTHING_WAITING
        return self._actions.approve(action.request.request_id, requester).message

    def _cancel(self, requester: Requester) -> str:
        if action := self._waiting_for(requester):
            return self._actions.cancel(action.request.request_id, requester).message
        if self._question_for(requester):
            self._question = None
            return "OK, never mind."
        return "There is nothing to cancel."

    def _stop_or_cancel(self, requester: Requester) -> str:
        busy = self._question_for(requester) or self._waiting_for(requester)
        return self._cancel(requester) if busy else self._stop(requester)

    def _stop(self, requester: Requester) -> str:
        self._question = None
        return self._actions.stop(requester).message

    def _resume(self, requester: Requester) -> str:
        return self._actions.resume(requester).message

    def _start_dry_run(self, requester: Requester) -> str:
        return self._actions.set_dry_run(True, requester).message

    def _end_dry_run(self, requester: Requester) -> str:
        return self._actions.set_dry_run(False, requester).message

    def _why(self, requester: Requester) -> str:
        return self._from_records(requester, lambda: self._explain_latest(requester))

    def _history(self, requester: Requester) -> str:
        return self._from_records(requester, self._list_recent)

    def _waiting(self, requester: Requester) -> str:
        return self._from_records(requester, self._list_waiting)

    def _status(self, requester: Requester) -> str:
        if not self._policy.may_see_records(requester):
            return "I am running."
        return self._diagnostics.report()

    # Reports

    def _from_records(self, requester: Requester, report: Callable[[], str]) -> str:
        if not self._policy.may_see_records(requester):
            return "Only people who live here can ask about that."
        return report()

    def _explain_latest(self, reader: Requester) -> str:
        latest = self._audit.recent(limit=1)
        if not latest:
            return "I have not done anything."
        return self._audit.explain(latest[0].request_id, reader)

    def _list_recent(self) -> str:
        lines = [
            f"  {event.at.astimezone():%d %b %H:%M}  {event.stage:<9}  {event.summary}"
            for event in self._audit.recent()
        ]
        return "\n".join(["Newest first:", *lines]) if lines else "I have not done anything."

    def _list_waiting(self) -> str:
        lines = [f"  {action.summary}" for action in self._actions.waiting()]
        return "\n".join(["Waiting for a yes or no:", *lines]) if lines else "Nothing is waiting."

    # Memories

    def _remember(self, text: str, requester: Requester) -> str:
        content = _after(_TO_REMEMBER, text)
        # "Remember when we met?" is a question, not something to save.
        if content.endswith("?"):
            return self._recall(content, requester)
        if not content:
            return "What should I remember? For example: remember that I like spicy food."
        if content.lower().startswith("to "):
            return "I cannot remind you to do things yet, but I can remember facts."
        if self._actions.stopped:
            return "Emergency stop is on, so I did not save that."
        if self._actions.dry_run:
            return f"Dry run: nothing saved. I would remember that: {content}"
        if self._memories.remember(content, requester):
            return f"I will remember that: {content}"
        return "I already know that."

    def _recall(self, topic: str, requester: Requester) -> str:
        memories = self._memories.recall(topic, requester)
        if not memories:
            return f"I do not remember anything{' about that' if topic else ' yet'}."
        lines = [f"  {memory.content}" for memory in memories[:_MOST_SHOWN]]
        if hidden := len(memories) - len(lines):
            lines.append(f"  ... and {hidden} more. Ask about something specific to see them.")
        return "\n".join(["I remember:", *lines])


def _after(pattern: re.Pattern[str], text: str) -> str:
    """Return what follows the words that made this a memory request, as it was typed."""
    match = pattern.search(text)
    return match[1].strip() if match else ""
