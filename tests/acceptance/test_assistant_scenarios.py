"""Plays every conversation in docs/scenarios.md through the whole assistant, offline."""

from __future__ import annotations

import re
import socket
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mavis.actions import AuditTrail
from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock, numbered_ids
from mavis.config import Settings
from mavis.database import Database
from mavis.home import HomeSimulator
from mavis.home.wording import describe_state
from mavis.language import ModelUnavailableError, PhraseProvider, ScriptedProvider

DOCUMENT = Path(__file__).parents[2] / "docs" / "scenarios.md"
SCENARIOS = re.findall(
    r"^### (\d+\. .+?)\n\n```text\n(.+?)```", DOCUMENT.read_text(encoding="utf-8"), re.M | re.S
)
SPEAKERS = {
    "you": Requester("mavis-owner", "typed", 1.0),
    "you (voice)": Requester("mavis-owner", "voice", 0.95),
    "stranger": Requester(),
}


class SometimesScripted:
    """Understands phrases as usual, unless the scenario says what the model does next."""

    name = "test"

    def __init__(self, home: HomeSimulator) -> None:
        self.phrases = PhraseProvider(home.home, home.scenes)
        self.next = None

    def respond(self, prompt):
        line, self.next = self.next, None
        provider = self.phrases if line is None else ScriptedProvider([line])
        return provider.respond(prompt)

    def problem(self):
        return None


class Stage:
    """A home, a clock and an assistant that follow the lines of one conversation."""

    def __init__(self, folder: Path) -> None:
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        folder.mkdir()
        self.settings.log_path.touch()
        self.home = HomeSimulator.with_default_fixture()
        self.clock = ManualClock(datetime(2026, 1, 1, 12, tzinfo=UTC))
        self.ids = numbered_ids()
        self.model = SometimesScripted(self.home)
        self.finished = threading.Event()
        self.start_mavis()

    def start_mavis(self) -> None:
        self.mavis = create_orchestrator(
            self.settings,
            simulator=self.home,
            provider=self.model,
            clock=self.clock,
            new_id=self.ids,
            zone=UTC,
            model_timeout_seconds=0.5,
        )

    def play(self, script: str) -> list[str]:
        """Follow the script, check it, and return every reply."""
        replies = []
        # Indented lines belong to the line above them.
        for line in re.split(r"\n(?! )", script.strip()):
            kind, _, text = line.partition(": ")
            if line.startswith("* "):
                self.make_happen(line.removeprefix("* "))
            elif kind in SPEAKERS:
                replies.append(self.mavis.process(text, SPEAKERS[kind]))
            elif kind == "mavis":
                assert_matches(replies[-1], text.replace("\n  ", "\n"))
            elif kind == "shown":
                assert self.shown() == ([] if text == "nothing" else [text])
            elif kind == "state":
                assert text in self.device_states()
            else:
                raise ValueError(f"Unknown line in {DOCUMENT.name}: {line}")
        return replies

    def shown(self) -> list[str]:
        """Return what the owner would see appear now, as if it had been printed."""
        due = self.mavis.announcements(SPEAKERS["you"])
        for _, _, confirm in due:
            confirm()
        return [text for _, text, _ in due]

    def make_happen(self, event: str) -> None:
        if match := re.fullmatch(r"(\d+) (minutes|days) pass", event):
            self.clock.advance(**{match[2]: int(match[1])})
        elif match := re.fullmatch(r"the (\S+) breaks", event):
            self.home.break_device(match[1])
        elif match := re.fullmatch(r"the (\S+) is repaired", event):
            self.home.repair_device(match[1])
        elif match := re.fullmatch(r"the model answers (.+)", event):
            self.model.next = match[1]
        elif event == "the model is down":
            self.model.next = ModelUnavailableError("down")
        elif event == "the model is too slow":
            self.model.next = self.finished.wait
        elif event == "Mavis restarts":
            self.start_mavis()
        else:
            raise ValueError(f"Unknown event in {DOCUMENT.name}: {event}")

    def device_states(self) -> list[str]:
        states = self.home.snapshot()
        return [describe_state(d, states[d.device_id].values) for d in self.home.home.devices]

    def record(self) -> list[tuple]:
        audit = AuditTrail(Database(self.settings.database_path))
        return [audit.events_for(event.request_id) for event in audit.recent(limit=100)]


def assert_matches(reply: str, expected: str) -> None:
    pattern = ".*".join(map(re.escape, expected.split("...")))
    assert re.fullmatch(pattern, reply), f"Expected: {expected}\nMavis said: {reply}"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Mavis tried to use the network.")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.mark.parametrize("script", [s for _, s in SCENARIOS], ids=[name for name, _ in SCENARIOS])
def test_scenario(tmp_path, script):
    first, second = Stage(tmp_path / "first"), Stage(tmp_path / "second")
    try:
        # Playing it twice shows that the same words always lead to the same result.
        replies = [
            [reply.replace(str(stage.settings.log_path), "log") for reply in stage.play(script)]
            for stage in (first, second)
        ]
        assert replies[0] == replies[1]
        assert first.record() == second.record()
    finally:
        for stage in (first, second):
            stage.finished.set()


def test_every_scenario_in_the_document_is_played():
    headings = re.findall(r"^### (\d+)\.", DOCUMENT.read_text(encoding="utf-8"), re.M)

    assert [int(number) for number in headings] == list(range(1, len(SCENARIOS) + 1))
    assert len(SCENARIOS) >= 20
