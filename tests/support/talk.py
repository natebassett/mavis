"""A whole assistant to talk to, with a clock and a language model that the test controls."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from functools import partial

from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.config import Settings
from mavis.console import Announcer
from mavis.home import HomeSimulator, HouseholdMember, HouseholdRole, create_default_fixture
from mavis.language import LayeredProvider, PhraseProvider, ScriptedProvider

OWNER = Requester("mavis-owner", "typed", 1.0)
MEMBER = Requester("member", "typed", 1.0)
GUEST = Requester("mavis-guest", "typed", 1.0)
STRANGER = Requester()


class Talk:
    """An assistant in a folder, at noon on Friday 2 January 2026 in UTC, for two adults.

    Call it with a message to get the reply. ``model`` answers whatever the exact phrases leave
    to it, one line at a time, and fails like a missing model when there are no more lines.
    """

    def __init__(self, folder, model=()):
        self.folder = folder
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        self.settings.log_path.touch()
        fixture = create_default_fixture()
        adult = HouseholdMember("member", "Member", HouseholdRole.MEMBER)
        home = replace(fixture.home, members=(*fixture.home.members, adult))
        self.home = HomeSimulator(replace(fixture, home=home))
        self.clock = ManualClock(datetime(2026, 1, 2, 12, tzinfo=UTC))
        self.model = ScriptedProvider(model)
        self.start()

    def start(self, zone=UTC):
        """Start, or start again with everything that was saved."""
        phrases = PhraseProvider(self.home.home, self.home.scenes)
        self.mavis = create_orchestrator(
            self.settings,
            simulator=self.home,
            provider=LayeredProvider(phrases, self.model),
            clock=self.clock,
            zone=zone,
        )

    def __call__(self, text, requester=OWNER):
        return self.mavis.process(text, requester)

    def due(self, requester=OWNER):
        """Return the lines that are due for this person, without showing them."""
        return [line for _, line, _ in self.mavis.announcements(requester)]

    def announce(self, requester=OWNER):
        """Print what is due, as the console does every second."""
        due = partial(self.mavis.announcements, requester)
        Announcer(due, self.mavis.report_announcements).step()

    def files_with(self, text):
        """Return the names of the files that hold these bytes."""
        files = [path for path in self.folder.rglob("*") if path.is_file()]
        return [path.name for path in files if text in path.read_bytes()]
