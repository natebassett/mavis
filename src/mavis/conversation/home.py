"""Turns a message about the home into an answer, a question or a safe action."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from mavis.actions import Action, ActionNotWaitingError, ActionService, Stage
from mavis.capabilities import Requester
from mavis.conversation.just_now import JustNow
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.home import DeviceCommand
from mavis.language import ActionProposal, Clarification, ModelProvider, Prompt, consult

# Enough to finish any question, without carrying an old conversation along.
_LONGEST_EXCHANGE = 5


@dataclass(frozen=True, slots=True)
class Change:
    """What one message changed, for whatever else may refer to it."""

    action: Action
    # The whole request, or nothing if it took more than one message.
    said: str = ""

    @property
    def commands(self) -> tuple[DeviceCommand, ...]:
        """Every change that was made, in order."""
        return tuple(
            DeviceCommand(step.target, step.action, step.parameters) for step in self.action.steps
        )

    @property
    def it(self) -> str:
        """The device that "it" means next, if one was changed by name and not by a scene."""
        is_one = len(self.action.steps) == 1 and self.action.request.action != "apply-scene"
        return self.action.steps[0].target if is_one else ""


class HomeTalk:
    """Asks the language provider what a message means, and passes on what it proposes."""

    def __init__(
        self,
        actions: ActionService,
        provider: ModelProvider,
        waiting: WaitingPlace,
        just_changed: JustNow[Change],
        memories_for: Callable[[str, Requester], tuple[str, ...]],
        dim_level_of: Callable[[Requester], int | None],
        *,
        model_timeout_seconds: float,
    ) -> None:
        self._actions = actions
        self._provider = provider
        self._waiting = waiting
        self._just_changed = just_changed
        self._memories_for = memories_for
        self._dim_level_of = dim_level_of
        self._timeout = model_timeout_seconds

    def converse(
        self,
        text: str,
        requester: Requester,
        *,
        earlier: tuple[str, ...] = (),
        asked: str = "",
        it: str = "",
    ) -> str | None:
        """Reply to a message, or return None if nothing in it was understood.

        Args:
            text: The message.
            requester: Who sent it.
            earlier: The messages that led to a question which this one may answer.
            asked: That question.
            it: The device that "it" meant when the exchange began.

        Raises:
            ModelError: The language model gave no usable answer, so nothing was done.
        """
        change = self._just_changed.get(requester)
        it = it or (change.it if change else "")
        memories = self._memories_for(text, requester)
        prompt = Prompt(text, earlier, memories, asked, it, self._dim_level_of(requester))
        output = consult(self._provider, prompt, self._timeout)
        if output is None:
            return None
        if isinstance(output, ActionProposal):
            return self.propose(output, requester, said="" if earlier else text)
        notice = self._waiting.move_on(requester)
        if isinstance(output, Clarification):
            exchange = (*earlier, text)[-_LONGEST_EXCHANGE:]
            finish = partial(self.converse, earlier=exchange, asked=output.question, it=it)
            question = Question(text=output.question, asked=requester, words=finish)
            return notice + self._waiting.ask(question, requester)
        return notice + output.text

    def propose(self, proposal: ActionProposal, requester: Requester, *, said: str = "") -> str:
        """Pass on a proposal. Only the action service decides whether it happens."""
        # The conversation has moved on, so a later "yes" must not approve the earlier action.
        notice = self._waiting.move_on(requester)
        action = self._actions.submit(
            proposal.capability,
            proposal.action,
            proposal.parameters,
            requester,
            proposal.source,
        )
        if action.stage is Stage.WAITING:
            return notice + self._ask_to_approve(action, requester)
        self._note_change(action, requester, said)
        return notice + action.message

    def _note_change(self, action: Action, requester: Requester, said: str = "") -> None:
        """Let this and the next message refer to a change, if it was made."""
        if action.stage is Stage.SUCCEEDED and action.changes_state:
            self._just_changed.set(Change(action, said), requester)

    def _ask_to_approve(self, action: Action, requester: Requester) -> str:
        request_id = action.request.request_id

        def approve(approver: Requester) -> str:
            answered = self._actions.approve(request_id, approver)
            if answered.stage is Stage.WAITING:
                # This person may not approve it, so it keeps waiting for someone who may.
                self._waiting.ask(question, approver)
            self._note_change(answered, approver)
            return answered.message

        def decline(
            person: Requester, *, expired: str = "That request had already run out."
        ) -> str:
            try:
                return self._actions.cancel(request_id, person).message
            except ActionNotWaitingError:
                return expired

        question = Question(
            text=action.message,
            asked=requester,
            yes=approve,
            no=decline,
            moved_on=partial(decline, expired=""),
            is_shared=True,
            answer_by=action.answer_by,
        )
        return self._waiting.ask(question, requester)
