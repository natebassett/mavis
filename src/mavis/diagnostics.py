"""Checks that every part of Mavis is working, for the ``status`` command."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from importlib.util import find_spec

from mavis.actions import ActionService
from mavis.capabilities import CapabilityRegistry
from mavis.clock import Clock, system_clock
from mavis.config import Settings
from mavis.database import Database, backup_path_for, syncing_service
from mavis.language import ModelProvider


@dataclass(frozen=True, slots=True)
class Check:
    """The health of one part of Mavis."""

    name: str
    working: bool
    detail: str


class Diagnostics:
    """Reports what is working, what is not, and whether changes are allowed."""

    def __init__(
        self,
        settings: Settings,
        database: Database,
        registry: CapabilityRegistry,
        actions: ActionService,
        provider: ModelProvider,
        *,
        reminders_work: Callable[[], bool],
        clock: Clock = system_clock,
    ) -> None:
        self._settings = settings
        self._database = database
        self._registry = registry
        self._actions = actions
        self._provider = provider
        self._clock = clock
        self._reminders_work = reminders_work

    def checks(self) -> tuple[Check, ...]:
        """Check every part. Nothing here changes anything or leaves this computer."""
        log_path = self._settings.log_path
        log_exists = log_path.is_file()
        problem = self._provider.problem()
        enabled = {name: self._registry.configuration_for(name) for name in self._registry.names()}
        return (
            self._check_database(),
            Check("Log", log_exists, str(log_path) if log_exists else f"missing: {log_path}"),
            *self._check_privacy(),
            *self._check_backup(),
            *self._check_erasing(),
            *(
                Check(name.capitalize(), item.enabled, "on" if item.enabled else "turned off")
                for name, item in enabled.items()
            ),
            Check("Understanding", problem is None, problem or self._provider.name),
            *self._check_reminders(),
            # Optional, so its absence is not a problem.
            Check(
                "Search by meaning",
                True,
                "installed" if find_spec("sentence_transformers") else "not installed (optional)",
            ),
        )

    def report(self) -> str:
        """Describe the checks, any limits on changes and how many actions are waiting."""
        checks = self.checks()
        problems = [check.name for check in checks if not check.working]
        if self._actions.stopped:
            changes = "blocked by an emergency stop"
        else:
            changes = "practice only (dry run)" if self._actions.dry_run else "allowed"
        return "\n".join(
            [
                f"Problems with: {', '.join(problems)}." if problems else "Everything is working.",
                *(f"  {check.name}: {check.detail}" for check in checks),
                f"  Changes: {changes}",
                f"  Waiting for approval: {len(self._actions.waiting())}",
            ]
        )

    def _check_privacy(self) -> tuple[Check, ...]:
        """Warn about private files in a folder that is copied to the internet."""
        files = {"database": self._settings.database_path, "log": self._settings.log_path}
        copied = [
            f"{service} may copy the {name} to the internet"
            for name, path in files.items()
            if (service := syncing_service(path))
        ]
        if not copied:
            return ()
        return (Check("Privacy", False, f"{', and '.join(copied)}. See the README"),)

    def _check_backup(self) -> tuple[Check, ...]:
        """Warn about a backup that should have been deleted, because it holds private data."""
        if not self._database.has_overdue_backup(self._clock()):
            return ()
        path = backup_path_for(self._database.path)
        return (Check("Backup", False, f"too old, but it could not be deleted: {path}"),)

    def _check_erasing(self) -> tuple[Check, ...]:
        """Warn about erased text that may still be in a file."""
        try:
            if not self._database.has_traces():
                return ()
        except sqlite3.Error:
            # The database has a check of its own.
            return ()
        detail = "some erased text may still be in Mavis's files. I try again at every start"
        return (Check("Erasing", False, detail),)

    def _check_reminders(self) -> tuple[Check, ...]:
        """Warn if reminders that are due could not be shown."""
        if self._reminders_work():
            return ()
        return (Check("Reminders", False, "could not be shown. I am still trying"),)

    def _check_database(self) -> Check:
        try:
            with self._database.connect() as connection:
                health = connection.execute("PRAGMA quick_check").fetchone()[0]
                memories = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
                actions = connection.execute(
                    "SELECT COUNT(DISTINCT request_id) FROM action_events"
                ).fetchone()[0]
        except sqlite3.Error as error:
            return Check("Database", False, f"{error}: {self._database.path}")
        detail = f"{memories} memories, {actions} recorded actions"
        return Check("Database", health == "ok", detail if health == "ok" else "damaged")
