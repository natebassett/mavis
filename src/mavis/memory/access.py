"""The only way for the rest of Mavis to reach memories: limited by purpose and by person."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from mavis.capabilities import Requester
from mavis.memory.embeddings import EmbeddingUnavailableError
from mavis.memory.memories import Memory, MemoryStore

ALL_TYPES = frozenset({"*"})
# Below this score, a memory is usually about something else.
MINIMUM_SIMILARITY = 0.3
_SMALL_WORDS = frozenset(
    "a about an and are at did do does for from i in is it me my of on or that the this to was "
    "we what when where which who with you your".split()
)


class MemoryAccessError(PermissionError):
    """Raised when memories are off limits to this part of Mavis or to this person."""


@dataclass(frozen=True, slots=True)
class MemoryGrant:
    """The types of memory that one part of Mavis may read and add. By default, none."""

    read: frozenset[str] = frozenset()
    write: frozenset[str] = frozenset()


class MemoryGate:
    """Reads and adds memories within a grant, for people who may use them.

    A capability is given a gate and never the store, so it cannot reach more than it was granted.
    """

    def __init__(
        self, store: MemoryStore, grant: MemoryGrant, may_use: Callable[[Requester], bool]
    ) -> None:
        self._store = store
        self._grant = grant
        self._may_use = may_use

    def recall(
        self,
        topic: str,
        requester: Requester,
        *,
        limit: int | None = None,
        by_meaning: bool = True,
    ) -> tuple[Memory, ...]:
        """Return memories about a topic, best first, or the most important if it names nothing.

        Memories sharing words with the topic win. ``by_meaning`` also tries the embedding model,
        if it is installed, when there are none.

        Raises:
            MemoryAccessError: This part of Mavis or this person may not read memories.
        """
        self._check(self._grant.read, requester)
        everything = self._store.all()
        # The first of any repeated memories is the most important or newest.
        unique: dict[str, Memory] = {}
        for memory in everything:
            if _allows(self._grant.read, memory.memory_type):
                unique.setdefault(memory.content.casefold(), memory)
        memories = list(unique.values())
        wanted = _words(topic)
        if not wanted:
            return tuple(memories[:limit])

        shared = {memory: len(wanted & _words(memory.content)) for memory in memories}
        if best := max(shared.values(), default=0):
            return tuple(memory for memory in memories if shared[memory] == best)[:limit]
        if not by_meaning or not memories:
            return ()
        try:
            scored = self._store.search_meaning(topic, limit=len(everything))
        except EmbeddingUnavailableError:
            return ()
        close = [memory for memory, score in scored if score >= MINIMUM_SIMILARITY]
        return tuple(memory for memory in close if memory in memories)[:limit]

    def remember(self, content: str, requester: Requester, memory_type: str = "general") -> bool:
        """Add a memory. Returns False if the same one is already there.

        Raises:
            MemoryAccessError: This part of Mavis or this person may not add this type.
            ValueError: The content is blank.
        """
        self._check(self._grant.write, requester, memory_type)
        content = content.strip()
        if any(memory.content.casefold() == content.casefold() for memory in self._store.all()):
            return False
        self._store.add(content, memory_type)
        return True

    def _check(
        self, granted: frozenset[str], requester: Requester, memory_type: str | None = None
    ) -> None:
        if not granted or (memory_type is not None and not _allows(granted, memory_type)):
            raise MemoryAccessError("This part of Mavis was not given access to these memories.")
        if not self._may_use(requester):
            raise MemoryAccessError("I only keep personal things for people who live here.")


def _allows(granted: frozenset[str], memory_type: str) -> bool:
    return granted == ALL_TYPES or memory_type in granted


def _words(text: str) -> set[str]:
    """Return the words that carry meaning, treating "likes" and "like" as the same."""
    words = set(re.findall(r"\w+", text.casefold())) - _SMALL_WORDS
    return {word.removesuffix("s") if len(word) > 3 else word for word in words}
