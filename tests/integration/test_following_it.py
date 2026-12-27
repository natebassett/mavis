""" "It" means the one device this person just changed, and nothing else."""

from datetime import UTC, datetime

import pytest

from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.config import Settings
from mavis.home import HomeSimulator
from mavis.language import ActionProposal, LayeredProvider, PhraseProvider, ScriptedProvider

OWNER = Requester("mavis-owner", "typed", 1.0)
STRANGER = Requester()
WHICH = "Which device do you mean?"


class Talk:
    """A conversation whose language model fails the test if it is asked anything."""

    def __init__(self, folder):
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        self.home = HomeSimulator.with_default_fixture()
        self.clock = ManualClock(datetime(2026, 1, 1, tzinfo=UTC))
        self.model = ScriptedProvider([])
        self.start()

    def start(self):
        phrases = PhraseProvider(self.home.home, self.home.scenes)
        self.mavis = create_orchestrator(
            self.settings,
            simulator=self.home,
            provider=LayeredProvider(phrases, self.model),
            clock=self.clock,
        )

    def __call__(self, text, requester=OWNER):
        reply = self.mavis.process(text, requester)
        assert not self.model.prompts
        return reply


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


@pytest.mark.parametrize(
    ("first", "then", "reply"),
    [
        ("turn on the bedroom light", "turn it off", "Turned off the Bedroom Light."),
        ("turn on the bedroom light", "now turn it off please", "Turned off the Bedroom Light."),
        ("turn on the bedroom light", "is it on?", "The Bedroom Light is on, at 0% brightness."),
        ("dim the lamp to 30", "turn it on", "Turned on the Living Room Lamp."),
        ("turn on the lamp", "dim it to 30", "Set the Living Room Lamp to 30% brightness."),
        ("lock the front door", "is it locked?", "The Entrance Door Lock is locked."),
    ],
)
def test_it_is_the_device_that_was_just_changed(talk, first, then, reply):
    talk(first)

    assert talk(then) == reply


def test_it_can_be_followed_several_times(talk):
    talk("turn on the lamp")

    assert talk("dim it to 30") == "Set the Living Room Lamp to 30% brightness."
    assert talk("turn it off") == "Turned off the Living Room Lamp."


def test_it_is_kept_while_mavis_asks_how_bright(talk):
    talk("turn on the lamp")

    assert talk("turn it up") == "How bright should the Living Room Lamp be, from 0 to 100?"
    assert talk("70") == "Set the Living Room Lamp to 70% brightness."


def test_unlocking_it_still_needs_a_yes(talk):
    talk("lock the front door")

    assert talk("unlock it").startswith("This would unlock the Entrance Door Lock")
    assert talk("yes") == "Unlocked the Entrance Door Lock."
    assert talk("lock it") == "Locked the Entrance Door Lock."


@pytest.mark.parametrize(
    "between",
    ["hello", "is the door locked?", "movie time", "unlock the front door", "dance", "why"],
)
def test_anything_else_clears_it(talk, between):
    talk("turn on the bedroom light")
    if between != "dance":
        talk(between)
        talk("no") if between.startswith("unlock") else None
    else:
        talk.home.break_device("bedroom-light")
        talk("turn it off")

    assert talk("turn it off") == WHICH


@pytest.mark.parametrize("limit", ["dry run", "emergency stop"])
def test_a_change_that_did_not_happen_is_not_it(talk, limit):
    talk(limit)
    talk("turn on the bedroom light")

    assert talk("turn it off") == WHICH


def test_it_is_forgotten_after_two_minutes_and_after_a_restart(talk):
    talk("turn on the bedroom light")
    talk.clock.advance(minutes=2)
    assert talk("turn it off") == WHICH

    talk("turn on the bedroom light")
    talk.start()
    assert talk("turn it off") == WHICH


@pytest.mark.parametrize("message", ["don't turn it off", "turn it off?", "turn it off at 9"])
def test_a_refusal_a_question_and_a_later_time_change_nothing(talk, message):
    talk("turn on the bedroom light")

    talk(message)

    assert talk.home.state_for("bedroom-light").values["power"]


def test_nobody_follows_another_persons_it(talk):
    talk("turn on the bedroom light")
    assert talk("turn it off", STRANGER) == WHICH

    talk("turn on the kitchen light", STRANGER)
    assert talk("turn it off", STRANGER) == WHICH


def test_asking_whether_to_turn_it_off_changes_nothing_even_if_the_model_wants_to(talk):
    talk("turn on the bedroom light")
    turn_off = {"device_id": "bedroom-light", "power": False}
    talk.model = ScriptedProvider([ActionProposal("home", "set-power", turn_off)])
    talk.start()

    reply = talk.mavis.process("should I turn it off?", OWNER)

    assert reply.startswith("Was that a question?")
    assert talk.home.state_for("bedroom-light").values["power"]
