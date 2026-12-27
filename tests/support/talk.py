"""A whole assistant to talk to, with a clock and a language model that the test controls."""

from __future__ import annotations

from datetime import UTC, datetime

from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.config import Settings
from mavis.home import HomeSimulator
from mavis.language import LayeredProvider, PhraseProvider, ScriptedProvider

OWNER = Requester("mavis-owner", "typed", 1.0)
STRANGER = Requester()


class Talk:
    """An assistant in a folder, at noon on Friday 2 January 2026 in UTC.

    Call it with a message to get the reply. ``model`` answers whatever the exact phrases leave
    to it, one line at a time, and fails like a missing model when there are no more lines.
    """

    def __init__(self, folder, model=()):
        self.folder = folder
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        self.settings.log_path.touch()
        self.home = HomeSimulator.with_default_fixture()
        self.clock = ManualClock(datetime(2026, 1, 2, 12, tzinfo=UTC))
        self.model = ScriptedProvider(model)
        self.start()

    def start(self):
        """Start, or start again with everything that was saved."""
        phrases = PhraseProvider(self.home.home, self.home.scenes)
        self.mavis = create_orchestrator(
            self.settings,
            simulator=self.home,
            provider=LayeredProvider(phrases, self.model),
            clock=self.clock,
            zone=UTC,
        )

    def __call__(self, text, requester=OWNER):
        return self.mavis.process(text, requester)

    def files_with(self, text):
        """Return the names of the files that hold these bytes."""
        files = [path for path in self.folder.rglob("*") if path.is_file()]
        return [path.name for path in files if text in path.read_bytes()]
