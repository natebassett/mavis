"""The conversation: turns each message into an answer, a question or a safe action."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable

from mavis.actions import Action, ActionService, AuditTrail, SafetyPolicy, Stage
from mavis.capabilities import Requester
from mavis.diagnostics import Diagnostics
from mavis.intent import IntentType, route
from mavis.language import (
    ActionProposal,
    Clarification,
    ModelError,
    ModelProvider,
    Output,
    Prompt,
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
_MODEL_FAILED = "I could not work that out, so nothing was changed. Say 'help' for what I can do."

_TO_REMEMBER = re.compile(
    r"\b(?:remember(?: that| this)?|note that|save this|store this)\b[\s:,-]*(.*)",
    re.IGNORECASE | re.DOTALL,
)
_TO_RECALL = re.compile(
    r"\b(?:know about|remember|recall|stored|memory)\b(?: about| that)?\b(.*)",
    re.IGNORECASE | re.DOTALL,
)
_MOST_SHOWN = 10
# Enough to finish any question, without carrying an old conversation along.
_LONGEST_EXCHANGE = 5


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
        model_timeout_seconds: float = 30,
    ) -> None:
        self._actions = actions
        self._policy = policy
        self._audit = audit
        self._memories = memories
        self._provider = provider
        self._diagnostics = diagnostics
        self._model_timeout = model_timeout_seconds
        self._question: str | None = None
        self._earlier: tuple[str, ...] = ()
        self._waiting_id: str | None = None

        # Exact phrases, so that no model decides what counts as a "yes" or a "stop".
        self._commands: dict[str, Callable[[Requester], str]] = {}
        for phrases, command in (
            ("yes|y|yeah|yep|yes do it|yes go ahead|go ahead|do it|confirm|approve", self._approve),
            ("no|n|nope|no don't|don't|don't do it|cancel|cancel it|cancel that", self._cancel),
            ("never mind|nevermind|forget it", self._cancel),
            ("stop", self._stop_or_cancel),
            ("emergency stop|stop everything|stop all", self._stop),
            ("resume|end emergency stop|stop emergency stop", self._resume),
            ("dry run|dry run on|start dry run|turn on dry run", self._start_dry_run),
            ("dry run off|end dry run|stop dry run|turn off dry run", self._end_dry_run),
            ("why|why did you do that|why not|explain|what happened|what did you do", self._why),
            ("history|show history|what have you done", self._history),
            ("waiting|pending|what is waiting|what's waiting", self._waiting),
            ("status|system status|diagnostics|health|are you online|are you ok", self._status),
        ):
            self._commands.update(dict.fromkeys(phrases.split("|"), command))

    def process(self, text: str, requester: Requester) -> str:
        """Return the reply to one message from this person."""
        text = text.strip()
        if not text:
            return "I didn't catch that."
        if command := self._commands.get(clean(text)):
            return command(requester)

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
        prompt = Prompt(text, self._earlier, self._related_memories(text, requester))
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
            if self._question:
                return f"I did not understand that. {self._question} Say 'cancel' to drop it."
            if action := self._waiting_action():
                return f"I did not understand that. Say 'yes' or 'no': {action.message}"
            return not_understood

        # The conversation has moved on, so a later "yes" must not approve the earlier action.
        notice = f"{self._cancel(requester)}\n" if self._waiting_action() else ""
        return notice + self._answer(output, text, requester)

    def _answer(self, output: Output, text: str, requester: Requester) -> str:
        """Ask the provider's question, say its reply, or submit the action it proposes."""
        if isinstance(output, Clarification):
            self._question = output.question
            self._earlier = (*self._earlier, text)[-_LONGEST_EXCHANGE:]
            return output.question
        self._drop_question()
        if not isinstance(output, ActionProposal):
            return output.text

        # Only the action service decides whether a proposal happens.
        action = self._actions.submit(
            output.capability, output.action, output.parameters, requester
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

    def _waiting_action(self) -> Action | None:
        waiting = self._actions.waiting()
        return next((a for a in waiting if a.request.request_id == self._waiting_id), None)

    def _drop_question(self) -> None:
        self._question, self._earlier = None, ()

    # Exact commands

    def _approve(self, requester: Requester) -> str:
        if action := self._waiting_action():
            return self._actions.approve(action.request.request_id, requester).message
        if self._question:
            return f"I need a little more. {self._question}"
        return "Nothing is waiting for a yes. I only wait two minutes, so please ask me again."

    def _cancel(self, requester: Requester) -> str:
        if action := self._waiting_action():
            return self._actions.cancel(action.request.request_id, requester).message
        if self._question:
            self._drop_question()
            return "OK, never mind."
        return "There is nothing to cancel."

    def _stop_or_cancel(self, requester: Requester) -> str:
        busy = self._question or self._waiting_action()
        return self._cancel(requester) if busy else self._stop(requester)

    def _stop(self, requester: Requester) -> str:
        self._drop_question()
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
