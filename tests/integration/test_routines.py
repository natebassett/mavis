"""Routines are taught by typing, start with their exact phrase and allow nothing new."""

from dataclasses import replace

import pytest

from mavis.capabilities import IdentificationMethod
from mavis.database import Database
from tests.support.talk import GUEST, MEMBER, OWNER, STRANGER, Talk

LESSON = "Next time I say film night, dim the lamp to 20 and turn off the kitchen light"
READ_BACK = """Whenever you say "film night", I will:
  1. set the Living Room Lamp to 20% brightness
  2. turn off the Kitchen Main Light
Shall I save that?"""
SAVED = 'Saved. Say "film night" to start it.'
DONE = "The routine is set. Changed: Living Room Lamp."
NOT_YOURS = "Only the owner can teach or change routines, and only by typing."
NONE_YET = "There are no routines yet."
OWNER_BY_VOICE = replace(OWNER, method=IdentificationMethod.VOICE)


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


def teach(talk, lesson=LESSON):
    """Teach a routine and agree to it."""
    talk(lesson)
    assert talk("yes").startswith("Saved.")


def change_database(talk, statement):
    with Database(talk.settings.database_path).connect() as connection:
        connection.execute(statement)


def lamp(talk):
    return talk.home.state_for("living-room-lamp").values["brightness"]


def test_a_lesson_is_read_back_and_saved_only_after_a_yes(talk):
    before = talk.home.snapshot()

    assert talk(LESSON) == READ_BACK
    assert talk("no") == "OK, I did not save that."
    assert talk("routines").startswith(NONE_YET)
    assert talk(LESSON) == READ_BACK
    assert talk("yes") == SAVED
    assert talk.home.snapshot() == before

    assert talk("Film night!") == DONE
    assert lamp(talk) == 20


def test_it_is_still_there_after_a_restart_and_needs_no_model(talk):
    teach(talk)
    talk.start()

    assert talk("hey mavis, film night please") == DONE


@pytest.mark.parametrize("message", ["Film night?", "my film night was fun", "film nights"])
def test_only_the_exact_phrase_starts_it(talk, message):
    teach(talk)
    before = talk.home.snapshot()

    talk(message)

    assert talk.home.snapshot() == before


@pytest.mark.parametrize(
    "phrase",
    [
        "yes",
        "sure",
        "stop",
        "the second one",
        "2",
        "20 percent",
        "kitchen",
        "all lights",
        "movie time",
        "lock up",
        "status",
        "good morning",
        "why",
        "routines",
        "my routine",
        "remember me",
        "remind me",
        "forget me not",
        "call me maybe",
        "preferences",
    ],
)
def test_a_phrase_that_means_something_is_refused(talk, phrase):
    assert "already means something to me" in talk(f'when I say "{phrase}", turn on the lamp')
    assert talk("routines").startswith(NONE_YET)


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ("unlock the front door", "I cannot put unlocking in a routine"),
        ("turn on the lamp and turn off the lamp", "cannot be changed twice"),
        ("dim the lamp to 300", "Brightness must be a whole number from 0 to 100."),
        (
            "turn on the lamp, dim it to 5, turn on the bedroom light, dim it to 5, "
            "turn on the kitchen light and lock the front door",
            "at most 5 steps",
        ),
    ],
)
def test_what_a_routine_may_not_do(talk, steps, reason):
    assert reason in talk(f"when I say goodnight, {steps}")
    assert talk("routines").startswith(NONE_YET)


@pytest.mark.parametrize("person", [MEMBER, GUEST, STRANGER, OWNER_BY_VOICE])
def test_only_the_owner_can_teach_and_remove_and_only_by_typing(talk, person):
    assert talk(LESSON, person) == NOT_YOURS
    talk(LESSON)
    talk("yes", person)
    teach(talk)

    assert talk("remove routine film night", person) == NOT_YOURS
    assert '"film night"' in talk("routines")


def test_someone_else_can_use_one_but_only_for_what_they_may_do(talk):
    teach(talk)
    teach(talk, "when I say breakfast, turn on the kitchen coffee switch")

    assert talk("film night", GUEST) == DONE
    talk("breakfast", GUEST)
    assert talk.home.state_for("kitchen-coffee-switch").values["power"] is False


def test_routines_are_listed_replaced_and_removed(talk):
    teach(talk)

    assert "This replaces what it does now." in talk("when I say film night, turn on the lamp")
    talk("yes")
    assert talk("routines").splitlines()[1] == '  "film night": turn on the Living Room Lamp'
    assert talk("remove routine tea time").startswith('I have no routine called "tea time".')
    assert talk("forget my film night routine") == 'I have removed "film night".'
    assert talk("routines").startswith(NONE_YET)
    assert talk("routines", GUEST) == "I only keep personal things for people who live here."


def test_a_later_built_in_meaning_wins_and_says_so(talk):
    teach(talk)
    change_database(talk, "UPDATE routines SET phrase = 'movie time'")

    reply = talk("movie time")

    assert reply == (
        '"movie time" now has a built-in meaning, so your routine did not run.\n'
        "Movie Time is set. Changed: Living Room Lamp."
    )
    assert lamp(talk) == 35
    assert "so this never runs" in talk("routines")
    assert talk("remove routine movie time") == 'I have removed "movie time".'


def test_a_routine_that_no_longer_fits_the_home_says_so_and_does_nothing(talk):
    teach(talk)
    change_database(talk, "UPDATE routines SET steps = replace(steps, 'Lamp', 'Heater')")
    before = talk.home.snapshot()

    assert talk("film night").endswith("Please teach it to me again.")
    assert talk.home.snapshot() == before
    assert "this no longer works" in talk("routines")


@pytest.mark.parametrize("limit", ["dry run", "emergency stop"])
def test_limits_apply_to_teaching_and_to_using(talk, limit):
    teach(talk)
    talk(limit)
    before = talk.home.snapshot()

    talk("film night")
    talk("remove routine film night")
    talk("when I say goodnight, turn off the lamp")
    talk("yes")

    assert talk.home.snapshot() == before
    assert "film night" in talk("routines")
    assert "goodnight" not in talk("routines")


def test_a_routine_drops_a_question_that_was_waiting(talk):
    teach(talk)
    talk("unlock the front door")

    assert talk("film night").endswith(DONE)
    assert talk("yes").startswith("Nothing is waiting for a yes.")


def test_the_record_says_it_was_a_routine_but_not_its_phrase(talk):
    teach(talk)
    talk("film night")

    assert "routine" in talk("why")
    assert "film night" not in talk("history")


def test_saying_the_steps_first_explains_how_to_teach(talk):
    reply = talk("turn off the lamp whenever I say goodnight")

    assert reply.startswith("To teach me a routine, say the phrase, a comma")


def test_a_model_cannot_start_or_save_one(tmp_path):
    call = '{"type": "action", "capability": "home", "action": "apply-scene", '
    talk = Talk(tmp_path, [call + '"parameters": {"scene_id": "routine-1"}}'])
    teach(talk)
    before = talk.home.snapshot()

    talk("make it feel like the cinema")

    assert talk.home.snapshot() == before
