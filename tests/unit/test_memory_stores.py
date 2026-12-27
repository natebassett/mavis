import json
import sqlite3
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from mavis.clock import ManualClock
from mavis.database import Database
from mavis.memory import MemoryStore, PreferenceStore

ME = "olive"


class FakeEmbedder:
    """Counts a few letters, and records every call."""

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(texts)
        return [[float(text.count(letter)) for letter in "abc"] for text in texts]


@pytest.fixture
def database(tmp_path):
    return Database(tmp_path / "nested" / "mavis.sqlite3")


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def clock():
    return ManualClock(datetime(2026, 1, 1, 12, tzinfo=UTC))


@pytest.fixture
def store(database, embedder, clock):
    return MemoryStore(database, embedder, clock=clock, zone=UTC)


def stored_embedding(database, memory_id):
    with database.connect() as connection:
        row = connection.execute("SELECT embedding FROM memories WHERE id = ?", (memory_id,))
        return row.fetchone()["embedding"]


def test_each_person_has_their_own_preferences(database):
    preferences = PreferenceStore(database)
    assert preferences.get(ME, "name") is None

    preferences.set(ME, "name", "Sam")
    preferences.set(ME, "name", "  Olive   May ")
    preferences.set("max", "name", "Max")

    assert preferences.get(ME, "name") == "Olive May"
    preferences.delete(ME, "name")
    assert preferences.get(ME, "name") is None
    assert preferences.get("max", "name") == "Max"


@pytest.mark.parametrize("content", ["", "  \n"])
def test_blank_content_is_rejected(store, content):
    store.add(ME, "kept")

    with pytest.raises(ValueError):
        store.add(ME, content)
    with pytest.raises(ValueError):
        store.replace(store.all(ME)[0], content)


def test_connection_is_closed_after_use(database):
    with database.connect() as connection:
        pass

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_error_rolls_back_and_closes(database):
    with pytest.raises(RuntimeError), database.connect() as connection:
        connection.execute("INSERT INTO preferences VALUES ('olive', 'name', 'Olive', '', '')")
        raise RuntimeError

    assert PreferenceStore(database).get(ME, "name") is None
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_the_most_important_and_newest_come_first(store, clock):
    low = store.add(ME, "low", importance=1)
    high = store.add(ME, "high", importance=5)
    clock.advance(minutes=1)
    newer_low = store.add(ME, "newer low", importance=1)

    assert [memory.id for memory in store.all(ME)] == [high, newer_low, low]


def test_a_memory_that_changed_since_it_was_read_is_left_alone(store, clock):
    store.add(ME, "likes tea")
    [old] = store.all(ME)
    clock.advance(minutes=1)
    assert store.replace(old, "likes coffee")

    assert not store.replace(old, "likes milk")
    assert not store.erase(old)

    [memory] = store.all(ME)
    assert memory.content == "likes coffee"
    assert (memory.created_at, memory.updated_at) == (old.created_at, clock.now)


@pytest.mark.parametrize("change", ["erase", "replace"])
def test_copies_of_a_memory_go_with_it(store, change):
    for content in ("Likes tea", "likes TEA", "likes milk"):
        store.add(ME, content)
    store.add("max", "likes tea")
    tea = next(memory for memory in store.all(ME) if memory.content == "Likes tea")

    assert store.erase(tea) if change == "erase" else store.replace(tea, "likes coffee")

    left = {memory.content for memory in store.all(ME)}
    assert left == ({"likes milk"} if change == "erase" else {"likes milk", "likes coffee"})
    assert len(store.all("max")) == 1


@pytest.mark.parametrize(("hour", "is_known"), [(23, True), (24, False)])
def test_a_memory_lasts_to_the_end_of_its_last_day(store, clock, hour, is_known):
    store.add(ME, "aaa", ends_on=date(2026, 1, 2))
    clock.now = datetime(2026, 1, 2, tzinfo=UTC) + timedelta(hours=hour)

    assert bool(store.all(ME)) is is_known
    assert bool(store.search_meaning(ME, "a")) is is_known
    store.erase_ended()
    with store.database.connect() as connection:
        left = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    assert left == is_known


def test_the_last_day_is_the_one_where_the_person_lives(database, clock):
    store = MemoryStore(database, clock=clock, zone=timezone(timedelta(hours=-5)))
    store.add(ME, "on holiday", ends_on=date(2026, 1, 2))

    clock.now = datetime(2026, 1, 3, 4, 59, tzinfo=UTC)
    assert store.all(ME)
    clock.advance(minutes=1)
    assert not store.all(ME)


def test_meaning_search_fills_missing_embeddings_once(database, store, embedder):
    first = store.add(ME, "aaa")
    second = store.add(ME, "bbb")
    assert embedder.calls == []

    results = store.search_meaning(ME, "b", limit=1)

    assert [(memory.id, score) for memory, score in results] == [(second, 1.0)]
    assert json.loads(stored_embedding(database, first)) == [3.0, 0.0, 0.0]
    store.search_meaning(ME, "a")
    assert embedder.calls[-1] == ["a"]


def test_a_changed_memory_is_embedded_again(database, store):
    memory_id = store.add(ME, "aaa")
    store.search_meaning(ME, "a")

    store.replace(store.all(ME)[0], "ccc")
    assert stored_embedding(database, memory_id) is None
    [(_, score)] = store.search_meaning(ME, "c")

    assert score == 1.0


def test_empty_store_never_calls_the_model(store, embedder):
    assert store.search_meaning(ME, "anything") == []
    assert embedder.calls == []


def test_existing_database_still_opens(tmp_path):
    path = tmp_path / "old.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            memory_type TEXT DEFAULT 'general',
            importance INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            embedding TEXT,
            is_permanent INTEGER DEFAULT 0
        );
        INSERT INTO memories
        VALUES (
            7, 'old', 'note', 2, '2025-01-01 10:00:00', '2025-01-02 10:00:00', '[1.0, 0, 0]', 1
        );
        """
    )
    connection.close()
    embedder = FakeEmbedder()
    store = MemoryStore(Database(path), embedder)

    [(memory, score)] = store.search_meaning("mavis-owner", "a")

    assert (memory.id, memory.content, memory.memory_type) == (7, "old", "note")
    assert (memory.importance, memory.is_permanent) == (2, True)
    assert memory.created_at == datetime(2025, 1, 1, 10, tzinfo=UTC)
    assert memory.updated_at == datetime(2025, 1, 2, 10, tzinfo=UTC)
    assert (memory.source, memory.ends_on) == ("unknown", None)
    assert score == 1.0
    assert embedder.calls == [["a"]]
