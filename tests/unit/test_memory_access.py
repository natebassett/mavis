"""Who and what may reach stored memories."""

from datetime import date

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
ME = "olive"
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
    store.add(ME, "Likes spicy food", "preference", importance=3)
    store.add(ME, "The party is on Friday", "event")
    store.add(ME, "Sister is called Rosa", "person", importance=2)
    return store


@pytest.fixture
def gate(store):
    return MemoryGate(
        store, MemoryGrant(read=ALL_TYPES, write=ALL_TYPES), POLICY.may_keep_personal_data
    )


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
    store.add(ME, "Friday is laundry day")

    assert contents(gate.recall("friday party", OWNER)) == ["The party is on Friday"]
    assert len(gate.recall("friday", OWNER, limit=1)) == 1


def test_a_repeated_memory_is_returned_once(gate, store):
    store.add(ME, "likes spicy FOOD")

    for topic in ("spicy", "dinner", ""):
        assert contents(gate.recall(topic, OWNER)).count("Likes spicy food") == 1
        assert "likes spicy FOOD" not in contents(gate.recall(topic, OWNER))


def test_a_grant_limits_what_is_read_even_by_meaning(store):
    gate = MemoryGate(store, MemoryGrant(read=frozenset({"event"})), POLICY.may_keep_personal_data)

    assert contents(gate.recall("", OWNER)) == ["The party is on Friday"]
    assert gate.recall("food", OWNER) == ()
    assert gate.recall("dinner", OWNER) == ()


def test_the_default_grant_gives_nothing(store):
    gate = MemoryGate(store, MemoryGrant(), POLICY.may_keep_personal_data)

    with pytest.raises(MemoryAccessError):
        gate.recall("food", OWNER)
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", OWNER)


def test_a_grant_limits_which_types_are_added(store):
    gate = MemoryGate(store, MemoryGrant(write=frozenset({"event"})), POLICY.may_keep_personal_data)

    assert gate.remember("Dentist on Monday", OWNER, "event")
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", OWNER, "preference")
    assert len(store.all(ME)) == 4


@pytest.mark.parametrize("person", [GUEST, Requester(), Requester("olive", "voice", 0.5)])
def test_people_who_do_not_live_here_keep_nothing(gate, store, person):
    with pytest.raises(MemoryAccessError):
        gate.recall("", person)
    with pytest.raises(MemoryAccessError):
        gate.remember("Likes tea", person)
    assert len(store.all(ME)) == 3


@pytest.mark.parametrize("topic", ["", "sister", "dinner"])
def test_everyone_has_only_their_own_memories(gate, topic):
    assert gate.recall(topic, MEMBER) == ()

    assert gate.remember("Likes spicy food", MEMBER)

    assert contents(gate.recall("spicy", MEMBER)) == ["Likes spicy food"]
    assert len(gate.recall("", OWNER)) == 3


def test_the_same_thing_is_only_remembered_once(gate, store):
    assert gate.remember(" Likes tea ", OWNER)
    assert not gate.remember("likes TEA", OWNER)
    assert contents(gate.recall("tea", OWNER)) == ["Likes tea"]
    with pytest.raises(ValueError):
        gate.remember("  ", OWNER)


def test_saying_the_same_thing_again_can_change_when_it_ends(gate):
    friday = date(2126, 1, 4)
    gate.remember("Likes tea", OWNER)

    assert gate.remember("likes tea", OWNER, ends_on=friday)
    assert not gate.remember("likes tea", OWNER, ends_on=friday)

    [memory] = gate.recall("tea", OWNER)
    assert (memory.content, memory.ends_on, memory.source) == ("likes tea", friday, "typed")
