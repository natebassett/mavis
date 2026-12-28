"""Everyday messages, and memories saved and found by talking to the composed assistant."""

import pytest

from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.config import Settings

OWNER = Requester("mavis-owner", "typed", 1.0)


@pytest.fixture
def settings(tmp_path):
    return Settings("INFO", tmp_path / "logs" / "mavis.log", tmp_path / "mavis.sqlite3")


@pytest.fixture
def say(settings):
    orchestrator = create_orchestrator(settings)
    return lambda text, requester=OWNER: orchestrator.process(text, requester)


@pytest.mark.parametrize(
    ("message", "start"),
    [
        ("hello", "Hello."),
        ("help", "You can say things like:"),
        ("bye", "Goodbye."),
        ("purple monkey", "I did not understand that. Say 'help'"),
        ("   ", "I didn't catch that."),
    ],
)
def test_everyday_messages_get_a_useful_reply(say, message, start):
    assert say(message).startswith(start)


@pytest.mark.parametrize(
    "message",
    [
        "remember that my sister is called Rosa",
        "Hey Mavis, please remember: my sister is called Rosa",
        "Note that my sister is called Rosa",
    ],
)
def test_a_memory_is_saved_as_typed_and_found_again(say, message):
    assert say(message) == "I will remember that: my sister is called Rosa"

    for question in ("what do you know about my sister?", "do you remember Rosa", "recall sister"):
        assert say(question) == "I remember:\n  1. my sister is called Rosa (you told me today)"


def test_memories_last_after_a_restart(say, settings):
    say("remember that I like tea")

    restarted = create_orchestrator(settings)

    assert "I like tea" in restarted.process("what have you stored", OWNER)


def test_asking_about_me_lists_what_is_known(say):
    say("remember that I like tea")
    say("remember that I have a dog")

    assert say("What do you know about me?").count("\n") == 2


@pytest.mark.parametrize(
    ("message", "reply"),
    [
        ("remember", "What should I remember?"),
        ("also remember to buy milk", "I can remind you if you say when"),
        ("remember when we met?", "I do not remember anything"),
        ("what do you know about cars", "I do not remember anything"),
        ("don't remember this", "I did not understand that."),
    ],
)
def test_nothing_is_saved_by_mistake(say, message, reply):
    assert say(message).startswith(reply)
    assert say("what have you stored") == "I do not remember anything yet."


def test_a_long_list_says_how_much_it_leaves_out(say):
    for number in range(12):
        say(f"remember that fact {number} is true")

    lines = say("what have you stored").splitlines()

    assert len(lines) == 12
    assert lines[-1] == "  ... and 2 more. Ask about something specific to see them."


def test_the_same_fact_is_kept_once(say):
    say("remember that I like tea")

    assert say("remember that I like TEA") == "I already know that."


@pytest.mark.parametrize("message", ["remember that I like tea", "what do you know about tea"])
def test_strangers_cannot_use_memories(say, message):
    say("remember that tea is in the cupboard")

    assert say(message, Requester()) == "I only keep personal things for people who live here."
