"""The file with Mavis's own words, and what happens when there is a mistake in it."""

import pytest

from mavis.errors import StartupError
from mavis.manner import MANNER_FILE, load_manner

GOOD = """
greeting = "Hi{name}!"
goodbye = "Bye."
introduction = "I am Mavis."
help = "Just ask."
tone = "Be kind."
"""


@pytest.fixture
def load(tmp_path):
    def load(text):
        path = tmp_path / "manner.toml"
        path.write_text(text, encoding="utf-8")
        return load_manner(path)

    return load


def test_the_words_come_from_the_file(load):
    manner = load(GOOD)

    assert (manner.greeting, manner.help) == ("Hi{name}!", "Just ask.")


def test_the_real_file_is_right():
    assert load_manner(MANNER_FILE).help.startswith("You can say things like:")


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ('goodbye = "Bye."', "", "needs some words in quotes for 'goodbye'"),
        ('"Bye."', '"  "', "needs some words in quotes for 'goodbye'"),
        ('"Bye."', "7", "needs some words in quotes for 'goodbye'"),
        ("goodbye", "godbye", "has 'godbye' in it. It can only have greeting, goodbye,"),
        ("{name}", "{nme}", "'greeting' can only have {name} in braces"),
        ("{name}", "{name", "'greeting' can only have {name} in braces"),
        ('"Bye."', "Bye.", "I cannot read manner.toml: .*line 3"),
    ],
    ids=["missing", "blank", "a number", "misspelt", "wrong name", "open brace", "no quotes"],
)
def test_a_mistake_stops_mavis_with_a_clear_message(load, before, after, message):
    with pytest.raises(StartupError, match=message):
        load(GOOD.replace(before, after))


def test_a_missing_file_stops_mavis(tmp_path):
    with pytest.raises(StartupError, match="I cannot read gone.toml"):
        load_manner(tmp_path / "gone.toml")
