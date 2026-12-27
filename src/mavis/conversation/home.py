"""Turns a message about the home into an answer, a question or a safe action."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from mavis.actions import Action, ActionNotWaitingError, ActionService, Stage
from mavis.capabilities import Requester
from mavis.conversation.just_now import JustNow, Turns
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.language import ActionProposal, Clarification, ModelProvider, Prompt, consult

# Enough to finish any question, without carrying an old conversation along.
_LONGEST_EXCHANGE = 5


class HomeTalk:
    """Asks the language provider what a message means, and passes on what it proposes."""

    def __init__(
        self,
        actions: ActionService,
        provider: ModelProvider,
        waiting: WaitingPlace,
        turns: Turns,
        memories_for: Callable[[str, Requester], tuple[str, ...]],
        dim_level_of: Callable[[Requester], int | None],
        *,
        model_timeout_seconds: float,
    ) -> None:
        self._actions = actions
        self._provider = provider
        self._waiting = waiting
        self._changed: JustNow[str] = JustNow(turns)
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
        it = it or self._changed.get(requester) or ""
        memories = self._memories_for(text, requester)
        prompt = Prompt(text, earlier, memories, asked, it, self._dim_level_of(requester))
        output = consult(self._provider, prompt, self._timeout)
        if output is None:
            return None
        if isinstance(output, ActionProposal):
            return self.propose(output, requester)
        notice = self._waiting.move_on(requester)
        if isinstance(output, Clarification):
            exchange = (*earlier, text)[-_LONGEST_EXCHANGE:]
            finish = partial(self.converse, earlier=exchange, asked=output.question, it=it)
            question = Question(text=output.question, asked=requester, words=finish)
            return notice + self._waiting.ask(question, requester)
        return notice + output.text

    def propose(self, proposal: ActionProposal, requester: Requester) -> str:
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
        self._note_change(action, requester)
        return notice + action.message

    def _note_change(self, action: Action, requester: Requester) -> None:
        """Let "it" mean this device next, if exactly one was changed."""
        if (
            action.stage is Stage.SUCCEEDED
            and action.request.action != "apply-scene"
            and action.changes_state
            and len(action.steps) == 1
        ):
            self._changed.set(action.steps[0].target, requester)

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
