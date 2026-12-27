"""Who and what may reach stored memories."""

import pytest

from mavis.actions import SafetyPolicy
from mavis.capabilities import Requester
from mavis.database import Database
from mavis.home import Home, HouseholdMember, HouseholdRole
from mavis.memory import (
    ALL_TYPES,
    EmbeddingUnavailableError,
    MemoryAccessError,
    MemoryGate,
    MemoryGrant,
    MemoryStore,
)

OWNER, MEMBER, GUEST = (Requester(name, "typed", 1.0) for name in ("olive", "max", "gus"))
POLICY = SafetyPolicy(
    Home(
        "test-home",
        "Test Home",
        members=(
            HouseholdMember("olive", "Olive", HouseholdRole.OWNER),
            HouseholdMember("max", "Max", HouseholdRole.MEMBER),
            HouseholdMember("gus", "Gus", HouseholdRole.GUEST),
        ),
    )
)


class FakeEmbedder:
    """Treats "dinner" and "food" as nearly the same, or is missing altogether."""

    installed = True

    def embed(self, texts):
        if not self.installed:
            raise EmbeddingUnavailableError("not installed")
        return [[1.0, 0.0] if "food" in t or "dinner" in t else [0.0, 1.0] for t in texts]


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def store(tmp_path, embedder):
    store = MemoryStore(Database(tmp_path / "mavis.sqlite3"), embedder)
    store.add("Likes spicy food", "preference", importance=3)
    store.add("The party is on Friday", "event")
    store.add("Sister is called Rosa", "person", importance=2)
    return store


@pytest.fixture
def gate(store):
    return MemoryGate(store, MemoryGrant(read=ALL_TYPES, write=ALL_TYPES), POLICY.may_use_memories)


def contents(memories):
    return [memory.content for memory in memories]


@pytest.mark.parametrize(
    ("topic", "found"),
    [
        ("", ["Likes spicy food", "Sister is called Rosa", "The party is on Friday"]),
        ("me", ["Likes spicy food", "Sister is called Rosa", "The party is on Friday"]),
        ("what I like", ["Likes spicy food"]),
        ("my sister", ["Sister is called Rosa"]),
        ("the parties", []),
        ("art", []),
        ("dinner", ["Likes spicy food"]),
    ],
)
def test_recall_matches_whole_words_then_meaning(gate, embedder, topic, found):
    embedder.installed = topic == "dinner"

    assert contents(gate.recall(topic, OWNER)) == found


def test_recall_without_the_model_stays_quiet_and_can_skip_it(gate, embedder):
    assert gate.recall("dinner", OWNER, by_meaning=False) == ()
    embedder.installed = False
    assert gate.recall("dinner", OWNER) == ()


def test_recall_prefers_the_memory_sharing_most_words(gate, store):
    store.add("Friday is laundry day")

    assert contents(gate.recall("friday party", OWNER)) == ["The party is on Friday"]
    assert len(gate.recall("friday", OWNER, limit=1)) == 1


def test_a_repeated_memory_is_returned_once(gate, store):
    store.add("likes spicy FOOD")

    for topic in ("spicy", "dinner", ""):
        assert contents(gate.recall(topic, OWNER)).count("Likes spicy food") == 1
        assert "likes spicy FOOD" not in contents(gate.recall(topic, OWNER))


def test_a_grant_limits_what_is_read_even_by_meaning(store):
    gate = MemoryGate(store, MemoryGrant(read=frozenset({"event"})), POLICY.may_use_memories)

    assert contents(gate.recall("", OWNER)) == ["The party is on Friday"]
    assert gate.recall("food", OWNER) == ()
    assert gate.recall("dinner", OWNER) == ()


def test_the_default_grant_gives_nothing(store):
    gate = MemoryGate(store, MemoryGrant(), POLICY.may_use_memories)

    with pytest.raises(MemoryAccessError):
        gate.recall("food", OWNER)
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", OWNER)


def test_a_grant_limits_which_types_are_added(store):
    gate = MemoryGate(store, MemoryGrant(write=frozenset({"event"})), POLICY.may_use_memories)

    assert gate.remember("Dentist on Monday", OWNER, "event")
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", OWNER, "preference")
    assert len(store.all()) == 4


@pytest.mark.parametrize("person", [MEMBER, GUEST, Requester(), Requester("olive", "voice", 0.5)])
def test_memories_are_private_to_the_owner(gate, store, person):
    with pytest.raises(MemoryAccessError):
        gate.recall("", person)
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", person)
    assert len(store.all()) == 3


def test_the_same_thing_is_only_remembered_once(gate, store):
    assert gate.remember(" Likes tea ", OWNER)
    assert not gate.remember("likes TEA", OWNER)
    assert contents(store.search_text("tea")) == ["Likes tea"]
    with pytest.raises(ValueError):
        gate.remember("  ", OWNER)
