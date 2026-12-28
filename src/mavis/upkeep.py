"""Chores that keep promises about private data, such as erasing what has reached its end date."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date


class DailyUpkeep:
    """Does the chores at the start, and again whenever the day has changed."""

    def __init__(self, today: Callable[[], date], *chores: Callable[[], None]) -> None:
        self._today = today
        self._chores = chores
        self._done: date | None = None

    def __call__(self) -> None:
        """Do the chores unless they were already done today."""
        today = self._today()
        if today == self._done:
            return
        # Set first, so a chore that fails cannot stop every message of the day.
        self._done = today
        for chore in self._chores:
            chore()
