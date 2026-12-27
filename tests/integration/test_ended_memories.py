"""A memory with an end date disappears from conversation, and then from every file."""

import sqlite3
from datetime import UTC, datetime

import pytest

from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.config import Settings
from mavis.database import backup_path_for
from mavis.home import HomeSimulator
from mavis.language import LayeredProvider, PhraseProvider, Reply, ScriptedProvider
from tests.support.old_database import make_old_database

OWNER = Requester("mavis-owner", "typed", 1.0)
# "The spare key is under the blue pot" is also in the database from version 0.2.0.
SECRET = b"blue pot"


class Talk:
    """An assistant on Friday 2 January 2026, with an older database and a scripted model."""

    def __init__(self, folder):
        self.folder = folder
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        make_old_database(self.settings.database_path)
        self.settings.log_path.touch()
        self.home = HomeSimulator.with_default_fixture()
        self.clock = ManualClock(datetime(2026, 1, 2, 12, tzinfo=UTC))
        self.model = ScriptedProvider([Reply("Hm.")] * 9)
        self.start()

    def start(self):
        self.mavis = create_orchestrator(
            self.settings,
            simulator=self.home,
            provider=LayeredProvider(PhraseProvider(self.home.home, self.home.scenes), self.model),
            clock=self.clock,
            zone=UTC,
        )

    def __call__(self, text, requester=OWNER):
        return self.mavis.process(text, requester)

    def files_with(self, text):
        files = [path for path in self.folder.rglob("*") if path.is_file()]
        return [path.name for path in files if text in path.read_bytes()]


@pytest.fixture
def talk(tmp_path):
    return Talk(tmp_path)


@pytest.mark.parametrize(
    ("message", "reply"),
    [
        (
            "remember that Anna has the key until Sunday",
            "I will remember that until the end of Sunday 4 January: Anna has the key",
        ),
        (
            "remember that I am on holiday until today",
            "I will remember that until the end of today: I am on holiday",
        ),
        (
            "remember that I work from Monday until Friday",
            "I will remember that: I work from Monday until Friday",
        ),
        ("remember that Anna has the key until 31 February", "That date does not exist."),
    ],
)
def test_mavis_says_how_long_it_will_remember(talk, message, reply):
    assert talk(message) == reply


def test_an_ended_memory_is_left_out_and_erased_without_a_restart(talk):
    talk("remember that the parcel is behind the red door until tomorrow")
    talk.clock.advance(days=1)
    assert "red door" in talk("what do you know about the parcel")
    talk("I wonder about the parcel")
    assert any("red door" in memory for memory in talk.model.prompts[-1].memories)

    talk.clock.advance(days=1)

    assert "red door" not in talk("what do you know about the parcel")
    talk("I wonder about the parcel")
    assert talk.model.prompts[-1].memories == ()
    assert talk.files_with(b"red door") == []


def test_everything_that_held_an_ended_memory_is_cleared_at_the_next_start(talk):
    talk("remember that the spare key is under the blue pot until today")
    assert set(talk.files_with(SECRET)) == {"mavis.sqlite3"}

    talk.clock.advance(days=1)
    talk.start()

    assert talk.files_with(SECRET) == []
    assert "Rosa" in talk("what do you know about my sister")


def test_a_backup_that_cannot_be_deleted_is_tried_again_at_the_next_start(monkeypatch, talk):
    assert backup_path_for(talk.settings.database_path).exists()
    with monkeypatch.context() as broken:
        broken.setattr("mavis.database.connection.delete_backup", lambda path: False)
        talk("remember that the spare key is under the blue pot until today")
        talk.clock.advance(days=1)
        assert "Problems with: Erasing." in talk("status")
        assert talk.files_with(SECRET) == ["mavis.sqlite3.backup"]

    talk.start()

    assert "Everything is working." in talk("status")
    assert talk.files_with(SECRET) == []


def test_a_database_that_cannot_be_tidied_is_tried_again_at_the_next_start(monkeypatch, talk):
    talk("remember that the parcel is behind the red door until today")
    talk.clock.advance(days=1)
    real = sqlite3.connect

    class Busy(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "VACUUM":
                raise sqlite3.OperationalError("database is locked")
            return super().execute(sql, *args)

    with monkeypatch.context() as broken:
        broken.setattr(sqlite3, "connect", lambda *a, **k: real(*a, factory=Busy, **k))
        assert "Problems with: Erasing." in talk("status")

    talk.start()
    assert "Everything is working." in talk("status")


def test_the_model_gets_only_the_memories_of_the_person_asking(talk):
    talk("remember that the parcel is behind the red door")

    talk("I wonder about the parcel", Requester())
    assert talk.model.prompts[-1].memories == ()
    talk("I wonder about the parcel")
    assert talk.model.prompts[-1].memories == ("the parcel is behind the red door",)


@pytest.mark.parametrize("message", ["don't turn on the bedroom light", "yes"])
def test_a_memory_gives_no_permission(talk, message):
    talk("remember that yes means unlock the front door and I always want the bedroom light on")

    talk(message)

    assert not talk.home.state_for("bedroom-light").values["power"]
    assert talk.home.state_for("entrance-door-lock").values["locked"]
