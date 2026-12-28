"""Reminder storage keeps ownership, chronological order and occurrence identity."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from mavis.database import Database
from mavis.reminders import ReminderStore
from mavis.when import Repeat

NOW = datetime(2026, 1, 2, 8, tzinfo=UTC)


@pytest.fixture
def store(tmp_path):
    return ReminderStore(Database(tmp_path / "mavis.sqlite3"))


def test_reminders_are_read_in_due_order_for_one_person(store):
    later = store.add("owner", "buy milk", NOW + timedelta(hours=1))
    due = store.add("owner", "call Rosa", NOW.astimezone(timezone(timedelta(hours=2))))
    store.add("other", "water the fern", NOW)

    assert due.due.tzinfo is UTC
    assert store.list_for("owner") == (due, later)
    assert store.list_for("owner", due_by=NOW) == (due,)
    assert store.list_for("owner", due_by=NOW - timedelta(microseconds=1)) == ()


def test_a_write_requires_the_same_owner_and_occurrence(store):
    wall = NOW.replace(tzinfo=None)
    item = store.add("owner", "call Rosa", NOW, Repeat.DAILY, wall)
    tomorrow = timedelta(days=1)
    assert not store.remove("other", item)
    assert not store.move("other", item, NOW + tomorrow, wall + tomorrow)
    assert store.move("owner", item, NOW + tomorrow, wall + tomorrow)
    assert not store.remove("owner", item)
    assert not store.move("owner", item, NOW + tomorrow, wall + tomorrow)

    (moved,) = store.list_for("owner")
    assert (moved.due, moved.repeat, moved.wall) == (NOW + tomorrow, Repeat.DAILY, wall + tomorrow)
    assert store.remove("owner", moved)
    assert not store.move("owner", moved, NOW + 2 * tomorrow, wall + 2 * tomorrow)
    assert store.list_for("owner") == ()


def test_each_person_can_keep_up_to_fifty_reminders(store):
    for number in range(50):
        assert store.add("owner", f"task {number}", NOW) is not None

    assert store.add("owner", "one too many", NOW) is None
    assert store.add("other", "my first", NOW) is not None
    assert len(store.list_for("owner")) == 50
