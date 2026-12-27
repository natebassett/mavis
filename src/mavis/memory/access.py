"""The only way for the rest of Mavis to reach memories: limited by purpose and by person."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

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
    """The types of memory that one part of Mavis may read and change. By default, none."""

    read: frozenset[str] = frozenset()
    write: frozenset[str] = frozenset()


class MemoryGate:
    """Reads and changes memories within a grant, and only those of the person asking.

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
        member_id = self._check(self._grant.read, requester)
        everything = self._store.all(member_id)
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
            scored = self._store.search_meaning(member_id, topic, limit=len(everything))
        except EmbeddingUnavailableError:
            return ()
        close = [memory for memory, score in scored if score >= MINIMUM_SIMILARITY]
        return tuple(memory for memory in close if memory in memories)[:limit]

    def remember(
        self,
        content: str,
        requester: Requester,
        memory_type: str = "general",
        *,
        ends_on: date | None = None,
    ) -> bool:
        """Add a memory, or give the same one a new last day. Returns False if nothing is new.

        Raises:
            MemoryAccessError: This part of Mavis or this person may not add this type.
            ValueError: The content is blank.
        """
        member_id = self._check(self._grant.write, requester, memory_type)
        content = content.strip()
        said = content.casefold()
        for memory in self._store.all(member_id):
            if memory.content.casefold() == said:
                return memory.ends_on != ends_on and self._store.replace(
                    memory, content, source=requester.method, ends_on=ends_on
                )
        self._store.add(member_id, content, memory_type, source=requester.method, ends_on=ends_on)
        return True

    def correct(
        self, memory: Memory, content: str, requester: Requester, *, ends_on: date | None = None
    ) -> bool:
        """Write new content over one of this person's memories, and erase the old content.

        Returns:
            False if it has changed or gone since it was read, or was never theirs.

        Raises:
            MemoryAccessError: This part of Mavis or this person may not change it.
            ValueError: The content is blank.
        """
        return self._is_theirs(memory, requester) and self._store.replace(
            memory, content.strip(), source=requester.method, ends_on=ends_on
        )

    def forget(self, memory: Memory, requester: Requester) -> bool:
        """Erase one of this person's memories. Returns False if it has changed or gone.

        Raises:
            MemoryAccessError: This part of Mavis or this person may not erase it.
        """
        return self._is_theirs(memory, requester) and self._store.erase(memory)

    def _is_theirs(self, memory: Memory, requester: Requester) -> bool:
        return memory.member_id == self._check(self._grant.write, requester, memory.memory_type)

    def _check(
        self, granted: frozenset[str], requester: Requester, memory_type: str | None = None
    ) -> str:
        """Return whose memories may be used, or raise if they are off limits."""
        if not granted or (memory_type is not None and not _allows(granted, memory_type)):
            raise MemoryAccessError("This part of Mavis was not given access to these memories.")
        member_id = requester.known_member_id
        if member_id is None or not self._may_use(requester):
            raise MemoryAccessError("I only keep personal things for people who live here.")
        return member_id


def _allows(granted: frozenset[str], memory_type: str) -> bool:
    return granted == ALL_TYPES or memory_type in granted


def _words(text: str) -> set[str]:
    """Return the words that carry meaning, treating "likes" and "like" as the same."""
    words = set(re.findall(r"\w+", text.casefold())) - _SMALL_WORDS
    return {word.removesuffix("s") if len(word) > 3 else word for word in words}
