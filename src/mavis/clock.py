"""Where Mavis gets the time and new IDs, so tests and replays can supply their own."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import count
from uuid import uuid4

Clock = Callable[[], datetime]
IdSource = Callable[[], str]


def system_clock() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(UTC)


def random_id() -> str:
    """Return a new ID that will not repeat."""
    return str(uuid4())


class ManualClock:
    """A clock that only moves when told to."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        """Return the time it was last set to."""
        return self.now

    def advance(self, **amount: float) -> None:
        """Move forward, for example ``advance(minutes=5)``."""
        self.now += timedelta(**amount)


def numbered_ids(prefix: str = "request") -> IdSource:
    """Return a source of predictable IDs: request-1, request-2 and so on."""
    numbers = count(1)
    return lambda: f"{prefix}-{next(numbers)}"
