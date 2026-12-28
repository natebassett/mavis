"""Who may answer what Mavis asked, for how long, and what counts as a "yes"."""

from datetime import UTC, datetime, timedelta

import pytest

from mavis.actions import ActionService
from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.config import Settings
from mavis.home import HomeSimulator
from mavis.language import ScriptedProvider
from tests.support.talk import MEMBER
from tests.support.talk import Talk as HouseholdTalk

OWNER = Requester("mavis-owner", "typed", 1.0)
STRANGER = Requester()
UNLOCK = "This would unlock the Entrance Door Lock, which is high risk. Shall I go ahead?"


class Talk:
    """A conversation about the simulated home, with a clock the test controls."""

    def __init__(self, folder):
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        self.clock = ManualClock(datetime(2026, 1, 1, tzinfo=UTC))
        self.home = HomeSimulator.with_default_fixture()
        self.start()

    def start(self, provider=None, clock=None):
        self.mavis = create_orchestrator(
            self.settings, simulator=self.home, provider=provider, clock=clock or self.clock
        )

    def __call__(self, text, requester=OWNER):
        return self.mavis.process(text, requester)

    def value(self, device_id, name):
        return self.home.state_for(device_id).values[name]

    @property
    def locked(self):
        return self.value("entrance-door-lock", "locked")


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


@pytest.mark.parametrize(
    "answer", ["yes?", "do it?", "will you do it?", "can you confirm?", "Would you go ahead"]
)
def test_a_question_is_not_a_yes(talk, answer):
    talk("unlock the front door")

    assert talk(answer).endswith(UNLOCK)
    assert talk.locked
    assert talk("yes") == "Unlocked the Entrance Door Lock."


@pytest.mark.parametrize("limit", ["emergency stop", "dry run"])
@pytest.mark.parametrize("end", ["resume", "dry run off"])
def test_a_question_does_not_lift_a_limit(talk, limit, end):
    talk(limit)

    talk(f"{end}?")
    talk("turn on the kitchen light")

    assert not talk.value("kitchen-main-light", "power")


@pytest.mark.parametrize("message", ["hello", "remember this", "remember that I like tea", "help"])
def test_mavis_asks_again_after_talking_about_something_else(talk, message):
    talk("unlock the front door")

    assert talk(message).endswith(f"\n{UNLOCK}")
    assert talk.locked


def test_a_question_belongs_to_whoever_was_asked(talk):
    assert talk("turn on", STRANGER) == "Which device do you mean?"
    talk("coffee")
    assert not talk.value("kitchen-coffee-switch", "power")

    talk("turn on")
    talk("kitchen light", STRANGER)
    assert not talk.value("kitchen-main-light", "power")
    assert talk("kitchen light") == "Turned on the Kitchen Main Light."


def test_a_question_is_dropped_after_two_minutes(talk):
    talk("turn on")
    talk.clock.advance(minutes=2)
    talk("kitchen light")
    assert not talk.value("kitchen-main-light", "power")


def test_a_stranger_does_not_hear_what_the_owner_was_asked(talk):
    talk("unlock the front door")
    for message in ("blah", "yes", "waiting", "why", "status", "cancel"):
        assert "Entrance" not in talk(message, STRANGER)
    assert talk("turn on the lamp", STRANGER).startswith("I have cancelled an earlier request.\n")
    assert talk("yes").startswith("Nothing is waiting for a yes.")
    assert talk.locked

    question = {"type": "clarification", "question": "Your sister Rosa, or someone else?"}
    talk.start(ScriptedProvider([question]))
    assert "Rosa" in talk("call her")
    for message in ("yes", "blah", "cancel"):
        assert "Rosa" not in talk(message, STRANGER)


def test_a_yes_can_answer_a_question_from_the_model(talk):
    question = {"type": "clarification", "question": "Do you mean the lamp?"}
    talk.start(ScriptedProvider([question, {"type": "reply", "text": "The lamp it is."}]))
    talk("make it nice in here")
    assert talk("yes") == "The lamp it is."


def test_a_number_does_not_choose_a_brightness_before_the_light_is_known(talk):
    assert talk("dim the light").startswith("Which one do you mean")
    assert talk("2").startswith("I did not understand that. Which one do you mean")
    assert talk("kitchen") == "How bright should the Kitchen Main Light be, from 0 to 100?"
    assert talk("20") == (
        "Set the Kitchen Main Light to 20% brightness. It is switched off at the moment."
    )


def test_nothing_is_remembered_while_changes_are_stopped_or_only_practised(talk):
    talk("dry run")
    assert talk("remember that I like tea").startswith("Dry run: nothing changed.")
    talk("dry run off")
    talk("emergency stop")
    assert talk("remember that I like tea") == "Emergency stop is on, so I did not save that."
    talk("resume")
    assert talk("what do you know about tea").startswith("I do not remember anything")


def test_an_expired_request_is_not_described_as_waiting(talk):
    talk("unlock the front door")
    talk.clock.advance(minutes=10)
    assert "waiting" not in talk("history")
    assert UNLOCK not in talk("why").splitlines()[-1]


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_time_may_run_out_while_an_answer_is_handled(talk, answer):
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    step = timedelta(0)

    def clock():
        nonlocal moment
        moment += step
        return moment

    talk.start(clock=clock)
    # The two minutes end at the first look at the clock, then at the second, and so on.
    for looks in range(1, 12):
        talk("unlock the front door")
        step = timedelta(minutes=2) / looks
        assert talk(answer)
        step = timedelta(0)
        talk("lock the front door")


def test_a_broken_character_or_a_huge_message_is_handled(talk):
    assert talk("remember that \ud83d hi") == "I will remember that: ? hi"
    assert talk("x" + " please" * 8000).startswith("That is too long for me.")


def test_forget_it_drops_a_question_and_never_a_memory(talk):
    talk("remember that it is my birthday")
    talk("turn on the light")

    assert talk("forget it") == "OK, never mind."
    assert "it is my birthday" in talk("what do you know about my birthday?")


def test_waiting_shows_a_question_only_to_the_person_who_was_asked(talk):
    question = talk("turn on the light")

    assert talk("waiting") == f"I asked you: {question}"
    assert talk("waiting", Requester("mavis-guest", "typed", 1.0)) == (
        "Only people who live here can ask about that."
    )


@pytest.mark.parametrize("seconds", [1, 119, 120, 600])
@pytest.mark.parametrize("between", [None, "", "x" * 3000], ids=["at once", "blank", "too long"])
def test_a_yes_for_an_earlier_question_only_shows_someone_elses_request(tmp_path, seconds, between):
    talk = HouseholdTalk(tmp_path)
    talk("remember that I like tea", MEMBER)
    talk("what do you know about me?", MEMBER)
    talk("forget 1", MEMBER)
    talk.clock.advance(seconds=seconds)
    assert talk("unlock the front door") == UNLOCK
    if between is not None:
        talk(between, MEMBER)

    assert talk("yes", MEMBER) == UNLOCK
    assert talk("yes", MEMBER) == "Unlocked the Entrance Door Lock."


def test_someone_who_was_never_asked_sees_the_request_before_approving_it(tmp_path):
    talk = HouseholdTalk(tmp_path)
    talk("unlock the front door")

    assert talk("yes", MEMBER) == UNLOCK
    assert talk("yes", MEMBER) == "Unlocked the Entrance Door Lock."


@pytest.mark.parametrize(
    ("answer", "reply"),
    [
        ("no", "That request had already run out."),
        ("remind me to call Rosa at 7pm", "I will remind you today at 19:00: call Rosa."),
    ],
)
def test_an_approval_expiring_during_decline_keeps_the_reply(tmp_path, monkeypatch, answer, reply):
    talk = HouseholdTalk(tmp_path)
    assert talk("unlock the front door") == UNLOCK
    talk.clock.advance(seconds=119)
    cancel = ActionService.cancel

    def expire_then_cancel(service, request_id, requester):
        talk.clock.advance(seconds=1)
        return cancel(service, request_id, requester)

    monkeypatch.setattr(ActionService, "cancel", expire_then_cancel)

    assert talk(answer) == reply
