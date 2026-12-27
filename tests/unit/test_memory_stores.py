import json
import sqlite3

import pytest

from mavis.database import Database
from mavis.memory import MemoryStore, PreferenceStore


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
def store(database, embedder):
    return MemoryStore(database, embedder)


def stored_embedding(database, memory_id):
    with database.connect() as connection:
        row = connection.execute("SELECT embedding FROM memories WHERE id = ?", (memory_id,))
        return row.fetchone()["embedding"]


def test_preferences(database):
    preferences = PreferenceStore(database)
    assert preferences.get("voice") is None

    preferences.set("voice", "calm")
    preferences.set("voice", "bright")
    preferences.set("name", "Sam")

    assert preferences.get("voice") == "bright"
    assert list(preferences.all().items()) == [("name", "Sam"), ("voice", "bright")]
    assert preferences.delete("voice") is True
    assert preferences.delete("voice") is False


def test_saving_and_text_search_need_no_embedder(database):
    store = MemoryStore(database)
    memory_id = store.add("Buy Milk")
    store.update(memory_id, "Buy oat Milk")

    assert [memory.content for memory in store.search_text("milk")] == ["Buy oat Milk"]
    assert stored_embedding(database, memory_id) is None


@pytest.mark.parametrize("wildcard", ["%", "_"])
def test_wildcards_are_literal(store, wildcard):
    store.add("plain text")
    store.add(f"has {wildcard} sign")

    assert [m.content for m in store.search_text(wildcard)] == [f"has {wildcard} sign"]


@pytest.mark.parametrize("content", ["", "  \n"])
def test_blank_content_is_rejected(store, content):
    memory_id = store.add("kept")

    with pytest.raises(ValueError):
        store.add(content)
    with pytest.raises(ValueError):
        store.update(memory_id, content)


def test_connection_is_closed_after_use(database):
    with database.connect() as connection:
        pass

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_error_rolls_back_and_closes(database, store):
    with pytest.raises(RuntimeError), database.connect() as connection:
        connection.execute("INSERT INTO memories (content) VALUES ('lost')")
        raise RuntimeError

    assert store.all() == []
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_ordering_and_filters(store):
    low = store.add("low", importance=1)
    high = store.add("high", importance=5)
    kept = store.add("kept", importance=3, is_permanent=True)
    newer_low = store.add("newer low", importance=1)

    assert [m.id for m in store.all()] == [high, kept, newer_low, low]
    assert [m.id for m in store.all(minimum_importance=3)] == [high, kept]
    assert [m.id for m in store.all(permanent_only=True)] == [kept]
    assert store.all(minimum_importance=4, permanent_only=True) == []


def test_permanent_memories_need_permission_to_delete(store):
    memory_id = store.add("birthday", is_permanent=True)

    assert store.delete(memory_id) is False
    assert store.all()[0].is_permanent is True
    assert store.delete(memory_id, include_permanent=True) is True
    assert store.delete(memory_id, include_permanent=True) is False


def test_update_reports_missing_memory(store):
    assert store.update(99, "nothing") is False


def test_meaning_search_fills_missing_embeddings_once(database, store, embedder):
    first = store.add("aaa")
    second = store.add("bbb")
    assert embedder.calls == []

    results = store.search_meaning("b", limit=1)

    assert [(memory.id, score) for memory, score in results] == [(second, 1.0)]
    assert json.loads(stored_embedding(database, first)) == [3.0, 0.0, 0.0]
    store.search_meaning("a")
    assert embedder.calls[-1] == ["a"]


def test_updated_memory_is_embedded_again(database, store):
    memory_id = store.add("aaa")
    store.search_meaning("a")

    store.update(memory_id, "ccc")
    assert stored_embedding(database, memory_id) is None
    [(_, score)] = store.search_meaning("c")

    assert score == 1.0


def test_empty_store_never_calls_the_model(store, embedder):
    assert store.search_meaning("anything") == []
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

    [(memory, score)] = store.search_meaning("a")

    assert (memory.id, memory.content, memory.memory_type) == (7, "old", "note")
    assert (memory.importance, memory.is_permanent) == (2, True)
    assert (memory.created_at, memory.updated_at) == ("2025-01-01 10:00:00", "2025-01-02 10:00:00")
    assert score == 1.0
    assert embedder.calls == [["a"]]
