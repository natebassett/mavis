"""Habits are learned only from the one who asked for it, and only ever lead to a question."""

from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from mavis.capabilities import IdentificationMethod
from tests.support.talk import GUEST, MEMBER, OWNER, STRANGER, Talk

ON = "learn my habits"
OWNER_BY_VOICE = replace(OWNER, method=IdentificationMethod.VOICE)
FIRST = "turn on the kitchen light"
THEN = "turn on the kitchen coffee switch"
OFFER = (
    "On 4 of the last 28 days, you asked me to turn on the Kitchen Main Light, then turn on the "
    "Kitchen Coffee Switch. Shall I make that a routine?"
)
NOT_LOOKING = "I am not looking at your habits."


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


def live(talk, days, messages=(FIRST, THEN), person=OWNER):
    """Say the same things on each of the next days, and return the last reply."""
    reply = ""
    for _ in range(days):
        talk.clock.advance(days=1)
        talk.home.reset()
        for message in messages:
            talk.clock.advance(minutes=1)
            reply = talk(message, person)
    return reply


def test_a_habit_is_offered_on_the_fourth_day_and_becomes_a_routine(talk):
    talk(ON)
    assert OFFER not in live(talk, 3)

    assert live(talk, 1).endswith(f"\n{OFFER}")
    assert talk("yes") == "What should the phrase be?"
    assert "already means something" in talk("kitchen")
    assert talk("Breakfast").startswith('Whenever you say "breakfast", I will:\n  1. turn on')
    assert talk("yes") == 'Saved. Say "breakfast" to start it.'
    assert talk("breakfast").startswith("The routine is")
    assert "(you said yes)" in talk("habits")
    assert "Shall I" not in live(talk, 10)


def test_nothing_is_learned_until_it_is_turned_on_but_then_it_looks_back(talk):
    assert OFFER not in live(talk, 5)
    assert talk("habits").startswith(NOT_LOOKING)

    assert "in the last 28 days of my record" in talk(ON)

    assert "On 6 of the last 28 days" in live(talk, 1)


def test_turning_it_off_stops_it_at_once_even_in_a_dry_run(talk):
    talk(ON)
    live(talk, 3)
    talk("dry run")

    assert talk("stop learning my habits") == "OK, I no longer look at your habits."
    talk("dry run off")

    assert "Shall I" not in live(talk, 3)


def test_no_keeps_it_away_even_after_a_restart(talk):
    talk(ON)
    live(talk, 4)

    assert talk("no") == "OK, I will not suggest that again."
    talk.start()

    assert "Shall I" not in live(talk, 10)
    assert "(you said no)" in talk("habits")


def test_a_suggestion_without_an_answer_comes_back_after_a_week(talk):
    talk(ON)
    live(talk, 4)
    talk("turn off the bedroom light")

    assert "Shall I" not in live(talk, 6)
    assert "Shall I make that a routine?" in live(talk, 1)


def test_a_yes_that_belongs_to_something_else_is_never_an_answer(talk):
    talk(ON)
    live(talk, 4)
    talk("unlock the front door")
    talk("no")

    assert talk("yes").startswith("Nothing is waiting for a yes.")
    assert "(you have not said)" in talk("habits")


def test_stop_during_an_offer_is_an_emergency_stop(talk):
    talk(ON)
    live(talk, 4)

    assert talk("stop").startswith("Emergency stop is on.")


def test_erasing_forgets_everything_from_before(talk):
    talk(ON)
    live(talk, 4)
    talk("no")

    assert talk("forget my habits").startswith("I have erased")

    assert "I have not noticed any yet." in talk("habits")
    assert "Shall I" not in live(talk, 3)
    assert "On 4 of the last 28 days" in live(talk, 1)


@pytest.mark.parametrize(
    "messages",
    [
        ("lock the front door", FIRST),
        (FIRST, "is the kitchen light on?"),
        ("movie time", FIRST),
        (FIRST, "turn on the kitchen light and"),
        (FIRST, "turn off the kitchen light"),
    ],
    ids=["a lock", "a question", "a scene", "not understood", "the opposite"],
)
def test_what_is_not_a_habit(talk, messages):
    talk(ON)

    assert "Shall I" not in live(talk, 8, messages)


def test_what_the_model_worked_out_does_not_count(tmp_path):
    line = {
        "type": "action",
        "capability": "home",
        "action": "set-power",
        "parameters": {"device_id": "kitchen-coffee-switch", "power": True},
    }
    talk = Talk(tmp_path, [line] * 8)
    talk(ON)

    reply = live(talk, 8, (FIRST, "i could really do with a coffee"))

    assert reply == "Turned on the Kitchen Coffee Switch."


def test_routines_do_not_count(talk):
    talk(ON)
    talk(f"when I say breakfast, {THEN}")
    talk("yes")

    assert "Shall I" not in live(talk, 8, (FIRST, "breakfast"))


def test_what_someone_else_does_does_not_count(talk):
    talk(ON)

    for person in (MEMBER, GUEST, STRANGER):
        assert "Shall I" not in live(talk, 5, person=person)
    assert "Shall I" not in live(talk, 1)


@pytest.mark.parametrize("person", [MEMBER, GUEST, STRANGER])
def test_only_the_owner_can_turn_it_on_and_nobody_else_sees_it(talk, person):
    talk(ON)
    live(talk, 4)
    talk("no")

    assert talk(ON, person) == "Only the owner can turn this on, and not by voice."
    assert "Kitchen" not in talk("habits", person)
    talk("forget my habits", person)
    assert "(you said no)" in talk("habits")


def test_only_one_suggestion_a_day(talk):
    talk(ON)
    live(talk, 4, (FIRST, THEN))
    talk("no")
    talk.clock.advance(hours=2)

    assert "Shall I" not in talk("turn on the lamp") + talk("turn on the bedroom light")


def test_a_longer_habit_is_not_cut_short(talk):
    talk(ON)
    longer = (FIRST, THEN, "turn on the bedroom light")
    live(talk, 3, longer)

    assert "Shall I" not in live(talk, 1, longer[:2])
    assert "then turn on the Bedroom Light. Shall I" in talk(longer[2])


def test_only_a_habit_that_was_just_completed_is_offered(talk):
    live(talk, 4)
    talk(ON)

    assert "Shall I" not in live(talk, 1, (THEN,))
    assert "On 5 of the last 28 days" in live(talk, 1)


@pytest.mark.parametrize("message", ["forget my habits", "stop learning my habits"])
def test_an_open_offer_goes_when_habits_are_erased_or_stopped(talk, message):
    talk(ON)
    live(talk, 4)

    assert "Shall I" not in talk(message)

    assert talk("yes").startswith("Nothing is waiting for a yes.")
    assert talk("no") == "There is nothing to cancel."
    assert "(you said" not in talk("habits")


@pytest.mark.parametrize("answers", [["yes"], ["yes", "getting up"]], ids=["naming", "read back"])
def test_a_routine_that_an_offer_is_becoming_goes_with_the_habits(talk, answers):
    talk(ON)
    live(talk, 4)
    for answer in answers:
        talk(answer)

    assert "I have erased" in talk("forget my habits")

    talk("getting up")
    talk("yes")
    assert talk("routines").startswith("There are no routines yet.")


def test_a_voice_cannot_accept_an_offer(talk):
    talk(ON)
    live(talk, 4)

    assert talk("yes", OWNER_BY_VOICE).startswith("Only the owner can make that a routine")
    assert "(you said yes)" not in talk("habits")


@pytest.mark.parametrize("answer", ["yes", "no"])
def test_an_answer_is_not_saved_in_a_dry_run(talk, answer):
    talk(ON)
    live(talk, 4)
    talk("dry run")

    assert talk(answer).startswith("Dry run: nothing changed.")
    assert "(you have not said)" in talk("habits")


def test_a_habit_is_noticed_while_the_clocks_go_back(talk):
    talk.start(ZoneInfo("Europe/London"))
    talk.clock.now = datetime(2026, 10, 21, tzinfo=UTC)
    talk(ON)

    for day in (22, 23, 24, 25):
        # On the last day, 01:59 in London is followed by 01:00.
        for time, message in (((0, 59), FIRST), ((1, 1), THEN)):
            talk.clock.now = datetime(2026, 10, day, *time, tzinfo=UTC)
            reply = talk(message)

    assert "On 4 of the last 28 days" in reply
