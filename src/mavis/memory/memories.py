"""Saving, listing, searching and erasing each person's memories."""

from __future__ import annotations

import heapq
import json
from collections.abc import Iterable
from dataclasses import dataclass, fields
from datetime import UTC, date, datetime, tzinfo
from sqlite3 import Connection, Row

from mavis.capabilities import IdentificationMethod
from mavis.clock import Clock, system_clock
from mavis.database import Database
from mavis.memory.embeddings import Embedder, LocalEmbedder, cosine_similarity
from mavis.when import to_local


@dataclass(frozen=True, slots=True)
class Memory:
    """One stored memory."""

    id: int
    member_id: str
    content: str
    memory_type: str
    importance: int
    is_permanent: bool
    # How the person told Mavis. Memories from before version 0.3.0 do not say.
    source: IdentificationMethod
    # The last day it is true, or None if it does not end.
    ends_on: date | None
    created_at: datetime
    updated_at: datetime


COLUMNS = ", ".join(field.name for field in fields(Memory))
# Timestamps only resolve to one second, so the id settles ties.
ORDER = "ORDER BY importance DESC, created_at DESC, id DESC"
# Every read goes through this, so nobody sees another person's memories or one that has ended.
THEIRS = "member_id = :member_id AND (ends_on IS NULL OR ends_on >= :today)"


def _to_memory(row: Row) -> Memory:
    values = {field.name: row[field.name] for field in fields(Memory)}
    values["is_permanent"] = bool(values["is_permanent"])
    values["source"] = IdentificationMethod(values["source"])
    if values["ends_on"]:
        values["ends_on"] = date.fromisoformat(values["ends_on"])
    for name in ("created_at", "updated_at"):
        values[name] = datetime.fromisoformat(values[name]).replace(tzinfo=UTC)
    return Memory(**values)


def _require_text(content: str) -> None:
    if not content.strip():
        raise ValueError("Memory content must not be blank.")


class MemoryStore:
    """Memories kept in a database, most important and newest first."""

    def __init__(
        self,
        database: Database,
        embedder: Embedder | None = None,
        *,
        clock: Clock = system_clock,
        zone: tzinfo | None = None,
    ) -> None:
        self.database = database
        # LocalEmbedder loads nothing until it is first asked to embed.
        self.embedder = embedder or LocalEmbedder()
        self._clock = clock
        self._zone = zone

    def add(
        self,
        member_id: str,
        content: str,
        memory_type: str = "general",
        importance: int = 1,
        *,
        is_permanent: bool = False,
        source: IdentificationMethod = IdentificationMethod.UNKNOWN,
        ends_on: date | None = None,
    ) -> int:
        """Save a memory for one person and return its id."""
        _require_text(content)
        values = {
            "member_id": member_id,
            "content": content,
            "memory_type": memory_type,
            "importance": importance,
            "is_permanent": is_permanent,
            "source": source,
            "ends_on": ends_on and ends_on.isoformat(),
            "created_at": self._now(),
            "updated_at": self._now(),
        }
        with self.database.connect() as connection:
            return connection.execute(
                f"INSERT INTO memories ({', '.join(values)}) VALUES (:{', :'.join(values)})",
                values,
            ).lastrowid

    def all(self, member_id: str) -> list[Memory]:
        """List one person's memories."""
        with self.database.connect() as connection:
            return [_to_memory(row) for row in self._rows(connection, member_id)]

    def search_meaning(
        self, member_id: str, query: str, limit: int = 5
    ) -> list[tuple[Memory, float]]:
        """Return the person's memories closest in meaning to the query, with their scores.

        Raises:
            EmbeddingUnavailableError: The model is needed but cannot be loaded.
        """
        with self.database.connect() as connection:
            rows = self._rows(connection, member_id)
        if not rows:
            return []

        # The model runs between connections so that no write lock is held meanwhile.
        missing = [row for row in rows if row["embedding"] is None]
        query_vector, *new_vectors = self.embedder.embed(
            [query, *(row["content"] for row in missing)]
        )
        vectors = {row["id"]: vector for row, vector in zip(missing, new_vectors, strict=True)}
        if missing:
            with self.database.connect() as connection:
                # Matching on content skips rows that were edited while the model ran.
                connection.executemany(
                    "UPDATE memories SET embedding = ? WHERE id = ? AND content = ?",
                    [
                        (json.dumps(vectors[row["id"]]), row["id"], row["content"])
                        for row in missing
                    ],
                )

        scored = (
            (
                _to_memory(row),
                cosine_similarity(
                    query_vector, vectors.get(row["id"]) or json.loads(row["embedding"])
                ),
            )
            for row in rows
        )
        return heapq.nlargest(limit, scored, key=lambda pair: pair[1])

    def replace(
        self,
        memory: Memory,
        content: str,
        *,
        source: IdentificationMethod = IdentificationMethod.UNKNOWN,
        ends_on: date | None = None,
    ) -> bool:
        """Write new content over a memory, and erase the old content and any copy of it.

        Returns:
            False if the memory has changed or gone since it was read. Nothing is touched then.
        """
        _require_text(content)
        with self.database.erasing() as connection:
            if not (copies := self._copies_of(connection, memory)):
                return False
            _delete(connection, copies - {memory.id})
            # The old embedding no longer matches; the next meaning search remakes it.
            connection.execute(
                "UPDATE memories SET content = ?, source = ?, ends_on = ?, embedding = NULL, "
                "updated_at = ? WHERE id = ?",
                (content, source, ends_on and ends_on.isoformat(), self._now(), memory.id),
            )
        return True

    def erase(self, memory: Memory) -> bool:
        """Erase a memory and any copy of it. Returns False if it has changed or gone."""
        with self.database.erasing() as connection:
            copies = self._copies_of(connection, memory)
            _delete(connection, copies)
        return bool(copies)

    def erase_ended(self) -> None:
        """Erase everybody's memories whose last day is over."""
        with self.database.erasing() as connection:
            connection.execute("DELETE FROM memories WHERE ends_on < ?", (self._today(),))

    def _copies_of(self, connection: Connection, memory: Memory) -> set[int]:
        """Return the ids of a memory and of any that say the same, or nothing if it changed.

        Older versions could save the same thing twice, and a copy left behind would still tell.
        """
        memories = [_to_memory(row) for row in self._rows(connection, memory.member_id)]
        if memory not in memories:
            return set()
        said = memory.content.casefold()
        return {other.id for other in memories if other.content.casefold() == said}

    def _rows(self, connection: Connection, member_id: str) -> list[Row]:
        return connection.execute(
            f"SELECT {COLUMNS}, embedding FROM memories WHERE {THEIRS} {ORDER}",
            {"member_id": member_id, "today": self._today()},
        ).fetchall()

    def _now(self) -> str:
        return f"{self._clock().astimezone(UTC):%Y-%m-%d %H:%M:%S}"

    def _today(self) -> str:
        return to_local(self._clock(), self._zone).date().isoformat()


def _delete(connection: Connection, ids: Iterable[int]) -> None:
    connection.executemany("DELETE FROM memories WHERE id = ?", [(id_,) for id_ in ids])
