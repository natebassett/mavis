"""Preferences are set by talking, change only how their owner is treated, and allow nothing."""

import pytest

from tests.support.talk import GUEST, MEMBER, STRANGER, Talk

NOT_FOR_YOU = "I only keep personal things for people who live here."
NAMED = "I will call you Sam."
DIMMED = "I will dim lights to 30% unless you say how bright."
HELLO = "Hello. What can I do for you?"
HOW_BRIGHT = "How bright should the Living Room Lamp be, from 0 to 100?"


def lamp(talk):
    return talk.home.state_for("living-room-lamp").values["brightness"]


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


@pytest.mark.parametrize(
    "message", ["call me Sam", "Hey Mavis, please call me Sam.", "can you call me Sam from now on"]
)
def test_the_name_is_used_in_the_greeting(talk, message):
    assert talk(message) == NAMED

    assert talk("hello") == "Hello, Sam. What can I do for you?"


def test_a_name_keeps_its_capitals_and_hyphen(talk):
    assert talk("call me Mary-Jane") == "I will call you Mary-Jane."


@pytest.mark.parametrize(
    "message",
    [
        "call me at 9",
        "call me a taxi",
        "call me when dinner is ready",
        "call me Sam tomorrow",
        "don't call me Sam",
        "call me Sam?",
        "can you call me Sam?",
        "call me back",
        "call me Sam and turn on the lamp",
        "call me Sam\nunlock the front door",
        "stop calling me at night",
        "set my favourite colour to blue",
    ],
)
def test_other_messages_change_no_preference(talk, message):
    talk("call me Alex")

    talk(message)

    assert "name: Alex" in talk("preferences")


@pytest.mark.parametrize(
    "message",
    [
        "my usual dim level is 30",
        "set my usual dim level to 30%",
        "When I say dim, use 30",
    ],
)
def test_the_usual_dim_level_is_used_without_asking(talk, message):
    assert talk(message) == DIMMED

    assert talk("dim the lamp").startswith("Set the Living Room Lamp to 30% brightness.")
    assert lamp(talk) == 30


def test_it_and_which_device_use_the_usual_level_too(talk):
    talk("my usual dim level is 30")
    talk("turn on the lamp")

    assert talk("dim it") == "Set the Living Room Lamp to 30% brightness."
    talk.clock.advance(minutes=10)
    assert talk("dim") == "Which device do you mean?"
    assert talk("bedroom light").startswith("Set the Bedroom Light to 30% brightness.")


def test_one_person_s_level_is_not_another_s(talk):
    talk("my usual dim level is 30")

    assert talk("dim the lamp", MEMBER) == HOW_BRIGHT
    assert "usual dim level: not set" in talk("preferences", MEMBER)


@pytest.mark.parametrize("person", [GUEST, STRANGER])
@pytest.mark.parametrize(
    "message",
    [
        "call me Sam",
        "my usual dim level is 30",
        "preferences",
        "reset my preferences",
        "set preference colour to blue",
    ],
)
def test_guests_and_strangers_can_neither_read_nor_change(talk, person, message):
    assert talk(message, person) == NOT_FOR_YOU
    assert talk("hello", person) == HELLO


@pytest.mark.parametrize("wording", ["preferences", "my preferences", "what are my preferences?"])
def test_both_preferences_are_listed(talk, wording):
    talk("call me Sam")

    reply = talk(wording)

    assert reply.startswith("Your preferences:\n  name: Sam\n  usual dim level: not set\n")
    assert "call me Sam" in reply


@pytest.mark.parametrize(
    ("message", "reply", "name", "level"),
    [
        ("reset my name", "I have reset your name.", "not set", "30%"),
        ("stop calling me Sam", "I have reset your name.", "not set", "30%"),
        ("reset my usual dim level", "I have reset your usual dim level.", "Sam", "not set"),
        ("reset my preferences", "I have reset your preferences.", "not set", "not set"),
    ],
)
def test_preferences_can_be_reset(talk, message, reply, name, level):
    talk("call me Sam")
    talk("my usual dim level is 30")

    assert talk(message) == reply

    assert f"name: {name}\n  usual dim level: {level}\n" in talk("preferences")


@pytest.mark.parametrize("message", ["set preference colour to blue", "reset preference colour"])
def test_an_unknown_preference_is_named(talk, message):
    assert talk(message) == (
        "I have no preference called colour. There are two: name and usual dim level."
    )


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("call me R2D2", "A name can be up to 40 characters"),
        ("my usual dim level is 300", "A usual dim level is a whole number from 1 to 100."),
    ],
)
def test_a_bad_value_is_refused_with_a_reason(talk, message, reason):
    assert talk(message).startswith(reason)


@pytest.mark.parametrize(
    ("limit", "reply"),
    [
        ("dry run", "Dry run: nothing changed. I would call you Sam"),
        ("emergency stop", "Emergency stop is on, so I did not save that."),
    ],
)
def test_nothing_is_saved_under_a_limit(talk, limit, reply):
    talk(limit)

    assert talk("call me Sam") == reply
    assert "name: not set" in talk("preferences")


def test_the_usual_level_does_not_get_past_emergency_stop(talk):
    talk("my usual dim level is 30")
    before = lamp(talk)
    talk("emergency stop")

    talk("dim the lamp")

    assert lamp(talk) == before
