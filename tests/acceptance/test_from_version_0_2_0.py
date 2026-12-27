"""Someone who used version 0.2.0 carries on with their data, and can really forget some of it."""

import pytest

from mavis.database import backup_path_for
from tests.support.old_database import make_old_database
from tests.support.talk import STRANGER, Talk


@pytest.fixture
def talk(tmp_path):
    make_old_database(tmp_path / "mavis.sqlite3")
    return Talk(tmp_path)


def test_old_data_is_used_corrected_and_really_forgotten(talk):
    assert backup_path_for(talk.settings.database_path).exists()

    # Everything from before is there, for its owner only.
    listed = talk("what do you know about me?")
    assert [line.split(". ", 1)[1].split(" (")[0] for line in listed.splitlines()[1:]] == [
        "The boiler was serviced in May",
        "I like tea",
        "the spare key is under the blue pot",
        "my sister is called Rosa",
    ]
    assert "Rosa" not in talk("what do you know about me?", STRANGER)
    assert "unlock the Entrance Door Lock" in talk("history")

    # Old memories can be corrected and forgotten, and new kinds of things saved beside them.
    talk("what do you know about me?")
    talk("correct 2 to I like coffee")
    talk("yes")
    talk("what do you know about me?")
    talk("forget 3")
    assert talk("yes").startswith("I have forgotten")
    talk("when I say breakfast, turn on the kitchen light")
    talk("yes")
    talk("remind me at 8pm to call Rosa")
    talk("call me Sam")

    talk.start()

    assert talk("hello").startswith("Hello, Sam.")
    assert talk("breakfast").endswith("Changed: Kitchen Main Light.")
    assert "call Rosa" in talk("my reminders")
    left = talk("what do you know about me?")
    assert "I like coffee" in left and "boiler" in left and "Rosa" in left

    # Not in the database, its backup or the log.
    for forgotten in (b"spare key", b"blue pot", b"I like tea"):
        assert talk.files_with(forgotten) == []
    assert talk.files_with(b"I like coffee") == ["mavis.sqlite3"]
