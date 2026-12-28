"""Mavis's own words can be changed. What it says about safety cannot."""

from dataclasses import fields

import pytest

from mavis.manner import Manner
from tests.support.talk import Talk

PIRATE = Manner(
    greeting="Ahoy{name}!",
    goodbye="Farewell{name}!",
    introduction="I be Mavis.",
    help="Yer wish be my command.",
    tone="Talk like a pirate.",
)
SAFETY = (
    "unlock the front door",
    "maybe",
    "yes",
    "waiting",
    "dim the lamp to 200",
    "turn on the kitchen light",
    "emergency stop",
    "turn off the kitchen light",
    "resume",
    "dry run",
    "turn off the kitchen light",
    "dry run off",
    "unlock the front door",
    "no",
    "yes",
    "purple monkey",
    "why",
)


@pytest.fixture
def pirate(tmp_path, monkeypatch):
    monkeypatch.setattr("mavis.app.load_manner", lambda: PIRATE)
    return Talk(tmp_path)


def test_small_talk_follows_the_file(pirate):
    assert pirate("hello") == "Ahoy!"
    assert pirate("who are you?") == "I be Mavis."
    assert pirate("help") == "Yer wish be my command."
    pirate("call me Sam")
    assert pirate("hi") == "Ahoy, Sam!"
    assert pirate("goodbye") == "Farewell, Sam!"


def test_what_is_said_about_safety_does_not(tmp_path, pirate, monkeypatch):
    monkeypatch.undo()
    folder = tmp_path / "usual"
    folder.mkdir()
    usual = Talk(folder)

    assert [pirate(message) for message in SAFETY] == [usual(message) for message in SAFETY]


def test_only_small_talk_is_in_the_file():
    # Something new here needs a decision: is it really never about safety?
    names = [field.name for field in fields(Manner)]
    assert names == ["greeting", "goodbye", "introduction", "help", "tone"]
