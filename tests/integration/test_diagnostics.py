"""The status report notices each kind of problem."""

import pytest

from mavis.actions import ActionService, AuditTrail, SafetyPolicy
from mavis.capabilities import CapabilityConfiguration, CapabilityRegistry, Requester
from mavis.config import Settings
from mavis.database import Database
from mavis.diagnostics import Diagnostics
from mavis.home import HomeCapability, HomeSimulator
from mavis.language import ScriptedProvider

OWNER = Requester("mavis-owner", "typed", 1.0)


class Parts:
    """Diagnostics and the parts it checks."""

    def __init__(self, folder):
        folder.mkdir(exist_ok=True)
        self.settings = Settings("INFO", folder / "mavis.log", folder / "mavis.sqlite3")
        self.settings.log_path.touch()
        home = HomeSimulator.with_default_fixture()
        database = Database(self.settings.database_path)
        self.registry = CapabilityRegistry([HomeCapability(home)])
        self.actions = ActionService(self.registry, SafetyPolicy(home.home), AuditTrail(database))
        self.diagnostics = Diagnostics(
            self.settings,
            database,
            self.registry,
            self.actions,
            ScriptedProvider([]),
            reminders_work=lambda: True,
        )

    def report(self):
        return self.diagnostics.report().splitlines()


@pytest.fixture
def parts(tmp_path):
    return Parts(tmp_path)


def test_a_healthy_mavis(parts):
    report = parts.report()

    assert report[0] == "Everything is working."
    assert "  Database: 0 memories, 0 recorded actions" in report
    assert "  Understanding: script" in report


def test_problems_are_named_first(parts):
    parts.settings.log_path.unlink()
    parts.registry.configure(CapabilityConfiguration("home", enabled=False))

    report = parts.report()

    assert report[0] == "Problems with: Log, Home."
    assert f"  Log: missing: {parts.settings.log_path}" in report
    assert "  Home: turned off" in report


@pytest.mark.parametrize("content", [b"", b"not a database" * 100])
def test_an_unusable_database_is_reported_and_does_not_crash(parts, content):
    parts.settings.database_path.write_bytes(content)

    assert parts.report()[0] == "Problems with: Database."


def test_limits_and_waiting_actions_are_shown(parts):
    door = {"device_id": "entrance-door-lock", "locked": False}
    parts.actions.submit("home", "set-lock-state", door, OWNER)
    assert parts.report()[-2:] == ["  Changes: allowed", "  Waiting for approval: 1"]

    parts.actions.set_dry_run(True, OWNER)
    assert "  Changes: practice only (dry run)" in parts.report()

    parts.actions.stop(OWNER)
    assert parts.report()[-2:] == [
        "  Changes: blocked by an emergency stop",
        "  Waiting for approval: 0",
    ]


def test_data_in_a_synced_folder_is_a_problem(tmp_path):
    report = Parts(tmp_path / "OneDrive").report()

    assert report[0] == "Problems with: Privacy."
    assert any("OneDrive may copy the database to the internet" in line for line in report)
