"""Turns learning from habits on and off, and offers a routine when one is noticed."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from mavis.actions import SafetyPolicy
from mavis.capabilities import Requester, Source
from mavis.conversation.home import Change
from mavis.conversation.just_now import JustNow
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic, exact
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.home import DeviceCommand
from mavis.routines import Answer, Habits, Suggestion

_NOT_YOURS = "Only the owner can turn this on, and not by voice."
_MAY_NOT_TEACH = "Only the owner can make that a routine, and not by voice."
_STARTED = (
    "I will look at which lights and switches you change, in the last 28 days of my record and "
    "from now on. If you often change the same ones together, I will offer to make it a routine. "
    "Say 'stop learning my habits' at any time."
)
_ANSWERS = {
    Answer.NONE: "you have not said",
    Answer.YES: "you said yes",
    Answer.NO: "you said no",
}


class HabitTalk(Topic):
    """Everything someone can say about their habits."""

    about = re.compile(r"\bhabits?\b")

    def __init__(
        self,
        habits: Habits,
        policy: SafetyPolicy,
        gate: SaveGate,
        waiting: WaitingPlace,
        just_changed: JustNow[Change],
        describe: Callable[[Sequence[DeviceCommand]], Sequence[str]],
        ask_for_phrase: Callable[[Sequence[DeviceCommand], Requester], str],
    ) -> None:
        """Set up the topic.

        Args:
            habits: Finds habits, and keeps what was said about them.
            policy: Decides who may turn this on.
            gate: Checks emergency stop and dry run when something is saved.
            waiting: Holds the offer until it is answered.
            just_changed: What the message being answered has changed.
            describe: Says what each command does.
            ask_for_phrase: Goes on to teach the commands as a routine.
        """
        self._habits = habits
        self._policy = policy
        self._gate = gate
        self._waiting = waiting
        self._just_changed = just_changed
        self._describe = describe
        self._ask_for_phrase = ask_for_phrase
        self.commands = exact(
            {
                "learn my habits|start learning my habits|turn on habits|habits on": self._start,
                "stop learning my habits|don't learn my habits|turn off habits|habits off": (
                    self._stop
                ),
                "habits|my habits|list my habits|show my habits|what are my habits|"
                "what habits have you noticed": self._list,
            }
        )
        self.erasers = exact(
            {"forget my habits|erase my habits|delete my habits|clear my habits": self._erase}
        )

    def offer(self, requester: Requester) -> str:
        """Offer a routine if the change that was just made completes a habit."""
        change = self._just_changed.now(requester)
        if (
            change is None
            or change.action.request.source is not Source.PHRASE
            or len(change.commands) != 1
            or not self._waiting.is_empty
            or not self._policy.may_teach(requester)
            or not self._habits.is_on(requester.known_member_id)
        ):
            return ""
        suggestion = self._habits.suggest(requester.known_member_id, change.commands[0])
        if suggestion is None:
            return ""
        steps = ", then ".join(self._describe(suggestion.commands))
        # How often, but never when, because times would show when somebody is home.
        question = Question(
            text=f"On {suggestion.days} of the last 28 days, you asked me to {steps}. Shall I make "
            "that a routine?",
            asked=requester,
            yes=lambda person: self._accept(suggestion, person),
            no=lambda person: self._decline(suggestion, person),
            # Talking about something else is not a "no".
            moved_on=lambda person: "",
            is_offer=True,
        )
        return self._waiting.ask(question, requester)

    def _accept(self, suggestion: Suggestion, requester: Requester) -> str:
        # The offer was for a typed message, but a "yes" can come from a voice.
        if not self._policy.may_teach(requester):
            return _MAY_NOT_TEACH

        def accept() -> str:
            self._habits.answer(requester.known_member_id, suggestion, Answer.YES)
            return self._ask_for_phrase(suggestion.commands, requester)

        return self._gate.save(requester, "make that a routine.", accept)

    def _decline(self, suggestion: Suggestion, requester: Requester) -> str:
        def decline() -> str:
            self._habits.answer(requester.known_member_id, suggestion, Answer.NO)
            return "OK, I will not suggest that again."

        return self._gate.save(requester, "never suggest that again.", decline)

    def _start(self, requester: Requester) -> str:
        if not self._policy.may_teach(requester):
            return _NOT_YOURS

        def start() -> str:
            self._habits.switch(requester.known_member_id, True)
            return _STARTED

        return self._gate.save(requester, "look at your habits.", start)

    def _stop(self, requester: Requester) -> str:
        """Stop at once, even in an emergency stop or a dry run."""
        if reason := self._gate.not_for(requester):
            return reason
        # An open offer, or the routine it is becoming, came from what is no longer looked at.
        notice = self._waiting.move_on(requester)
        self._habits.switch(requester.known_member_id, False)
        return f"{notice}OK, I no longer look at your habits."

    def _erase(self, requester: Requester) -> str:
        def erase() -> str:
            notice = self._waiting.move_on(requester)
            self._habits.erase(requester.known_member_id)
            return (
                f"{notice}I have erased what I suggested and what you said to it. I will never "
                "look at anything from before now."
            )

        return self._gate.save(requester, "erase what I noticed.", erase, verb="erase")

    def _list(self, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        member = requester.known_member_id
        is_on = self._habits.is_on(member)
        lines = [
            "I am looking at your habits. Say 'stop learning my habits' to stop."
            if is_on
            else "I am not looking at your habits. Say 'learn my habits' to start."
        ]
        if suggested := self._habits.suggested(member):
            lines.append("I have suggested:")
            for suggestion in suggested:
                steps = ", then ".join(self._describe(suggestion.commands))
                lines.append(f"  {steps} ({_ANSWERS[suggestion.answer]})")
            lines.append("Say 'forget my habits' to erase this.")
        elif is_on:
            lines.append("I have not noticed any yet.")
        return "\n".join(lines)
