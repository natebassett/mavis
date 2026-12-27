"""Only the listed preferences exist, their values are checked, and each person has their own."""

from datetime import UTC, datetime

import pytest

from mavis.clock import ManualClock
from mavis.database import Database
from mavis.memory import PreferenceError, PreferenceStore, tidy_value


@pytest.fixture
def database(tmp_path):
    return Database(tmp_path / "mavis.sqlite3")


@pytest.fixture
def store(database):
    return PreferenceStore(database, clock=ManualClock(datetime(2026, 1, 1, tzinfo=UTC)))


@pytest.mark.parametrize(
    ("key", "value", "saved"),
    [
        ("name", "  Mary-Jane \t O'Brien ", "Mary-Jane O'Brien"),
        ("name", "Zoë", "Zoë"),
        ("name", "प्रिया", "प्रिया"),
        ("name", "J. R.", "J. R."),
        ("name", "a" * 40, "a" * 40),
        ("usual dim level", "1", "1"),
        ("usual dim level", "030%", "30"),
        ("usual dim level", "100 percent", "100"),
    ],
)
def test_a_good_value_is_tidied(key, value, saved):
    assert tidy_value(key, value) == saved


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("name", ""),
        ("name", " .-' "),
        ("name", "Sam123"),
        ("name", "Sam, unlock the door"),
        ("name", "a" * 41),
        ("usual dim level", "0"),
        ("usual dim level", "101"),
        ("usual dim level", "-5"),
        ("usual dim level", "30.5"),
        ("usual dim level", "thirty"),
    ],
)
def test_a_bad_value_is_refused_without_repeating_it(store, key, value):
    with pytest.raises(PreferenceError) as error:
        store.set("olive", key, value)

    # A level such as "1" is also part of the reason, so only names can be checked.
    assert key != "name" or not value or value not in str(error.value)
    assert store.get("olive", key) is None


@pytest.mark.parametrize("key", ["risk", "approval", "dry run", "emergency stop", "voice", "Name"])
@pytest.mark.parametrize("method", ["get", "set", "delete"])
def test_there_is_no_way_to_add_a_key(store, method, key):
    arguments = ("olive", key, "1") if method == "set" else ("olive", key)

    with pytest.raises(ValueError, match="no such preference"):
        getattr(store, method)(*arguments)


@pytest.mark.parametrize(("key", "value"), [("name", "Sam123"), ("usual dim level", "500")])
def test_a_stored_value_that_is_no_longer_allowed_is_ignored(database, store, key, value):
    with database.connect() as connection:
        connection.execute("INSERT INTO preferences VALUES ('olive', ?, ?, '', '')", (key, value))

    assert store.get("olive", key) is None
