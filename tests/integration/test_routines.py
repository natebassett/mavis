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
NOT_YOURS = "Only the owner can teach or change routines, and not by voice."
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
        "nah",
        "yes sir",
        "tonight",
        "7pm",
        "tomorrow morning",
        "change number 1 to tea",
        "do that whenever I say that",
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


@pytest.mark.parametrize("person", [GUEST, STRANGER])
def test_people_who_do_not_live_here_cannot_find_out_which_routines_there_are(talk, person):
    teach(talk)
    teach(talk, "when I say breakfast, turn off the lamp")
    change_database(talk, "UPDATE routines SET phrase = 'movie time' WHERE phrase = 'breakfast'")

    assert talk("remove routine film night", person) == talk("remove routine tea", person)
    known, unknown = (talk(f"forget my {name} routine", person) for name in ("film night", "tea"))
    assert known == unknown
    assert "routine" not in talk("movie time", person)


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


def test_a_question_that_takes_any_words_comes_before_a_routine(talk):
    teach(talk)
    before = talk.home.snapshot()

    talk("remind me at 8pm")
    assert talk("film night") == "I will remind you today at 20:00: film night."

    assert talk.home.snapshot() == before
    assert talk("film night") == DONE


def test_a_routine_can_be_removed_while_a_question_takes_any_words(talk):
    teach(talk)
    talk("remind me at 8pm")

    assert talk("remove routine film night") == 'I have removed "film night".'


def test_the_record_says_it_was_a_routine_but_not_its_phrase(talk):
    teach(talk)
    talk("film night")

    assert "routine" in talk("why")
    assert "film night" not in talk("history")


def test_saying_the_steps_first_explains_how_to_teach(talk):
    reply = talk("turn off the lamp whenever I say goodnight")

    assert reply.startswith("To teach me a routine, say the phrase, a comma")


DARK = "it's too dark in here"
LAMP_ON = {
    "type": "action",
    "capability": "home",
    "action": "set-power",
    "parameters": {"device_id": "living-room-lamp", "power": True},
}
KEEP = "do that whenever I say that"


def test_words_the_model_understood_become_instant(tmp_path):
    talk = Talk(tmp_path, [LAMP_ON])
    assert talk(DARK) == "Turned on the Living Room Lamp."

    assert talk(KEEP).startswith(f'Whenever you say "{DARK}", I will:\n  1. turn on the Living')
    assert talk.files_with(b"too dark") == []
    talk("yes")
    talk.home.reset()

    # The model has no more answers, so this one needs none.
    assert talk(DARK) == "The routine is set. Changed: Living Room Lamp."


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("i can hardly see anything at all in here", "A phrase can be one to six words"),
        ("lamp", '"lamp" already means something to me.'),
    ],
)
def test_words_that_cannot_be_a_phrase_need_another(tmp_path, message, reason):
    talk = Talk(tmp_path, [LAMP_ON])
    talk(message)

    reply = talk(KEEP)

    assert reply.startswith(reason) and reply.endswith("What should the phrase be?")
    assert talk("reading time").startswith('Whenever you say "reading time", I will:')


def test_a_change_that_took_a_question_needs_a_phrase_of_its_own(tmp_path):
    asked = {"type": "clarification", "question": "Which light?"}
    talk = Talk(tmp_path, [asked, LAMP_ON])
    talk(DARK)
    talk("the one next to the sofa")

    assert talk(KEEP) == "That took more than one message. What should the phrase be?"


def test_only_the_very_next_message_can_keep_it(tmp_path):
    talk = Talk(tmp_path, [LAMP_ON, LAMP_ON, LAMP_ON])
    nothing = "There is nothing to save."
    assert talk(KEEP).startswith(nothing)
    talk(DARK)
    talk("status")
    assert talk(KEEP).startswith(nothing)
    talk(DARK)
    talk.clock.advance(minutes=3)
    assert talk(KEEP).startswith(nothing)
    talk(DARK, MEMBER)
    assert talk(KEEP, MEMBER) == NOT_YOURS
    assert talk(KEEP).startswith(nothing)


@pytest.mark.parametrize(
    "change",
    [
        {"action": "read-state", "parameters": {"device_id": "living-room-lamp"}},
        {"action": "set-power", "parameters": {"device_id": "attic-fan", "power": True}},
    ],
    ids=["reading", "a failure"],
)
def test_what_changed_nothing_cannot_be_kept(tmp_path, change):
    talk = Talk(tmp_path, [{"type": "action", "capability": "home", **change}])
    talk("tell me more about the attic")

    assert talk(KEEP).startswith("There is nothing to save.")


def test_an_unlock_cannot_be_kept(tmp_path):
    unlock = {"device_id": "entrance-door-lock", "locked": False}
    line = {
        "type": "action",
        "capability": "home",
        "action": "set-lock-state",
        "parameters": unlock,
    }
    talk = Talk(tmp_path, [line])
    talk("let my sister in please")
    assert talk("yes").startswith("Unlocked")

    assert talk(KEEP).startswith("I cannot put unlocking in a routine")


def test_words_that_are_already_exact_need_no_routine(talk):
    talk("turn on the lamp")

    assert talk(KEEP) == "I already know those words, so there is nothing to save."


def test_a_model_cannot_start_or_save_one(tmp_path):
    call = '{"type": "action", "capability": "home", "action": "apply-scene", '
    talk = Talk(tmp_path, [call + '"parameters": {"scene_id": "routine-1"}}'])
    teach(talk)
    before = talk.home.snapshot()

    talk("make it feel like the cinema")

    assert talk.home.snapshot() == before


def test_saving_that_does_not_depend_on_what_others_do_meanwhile(tmp_path):
    talk = Talk(tmp_path, [LAMP_ON])
    talk(DARK)
    talk("turn off the kitchen light", MEMBER)

    assert talk(KEEP).startswith(f'Whenever you say "{DARK}", I will:')


def test_a_name_that_is_asked_for_may_replace_a_routine(tmp_path):
    talk = Talk(tmp_path, [LAMP_ON])
    teach(talk)
    talk("it is awfully dark in here now and I would really like to see what I am doing")

    assert "What should the phrase be?" in talk(KEEP)
    assert "This replaces what it does now." in talk("film night")
