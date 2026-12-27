"""Saving, listing and searching memories."""

import heapq
import json
from dataclasses import dataclass, fields

from mavis.memory.database import Database
from mavis.memory.embeddings import Embedder, LocalEmbedder, cosine_similarity


@dataclass(frozen=True, slots=True)
class Memory:
    """One stored memory. Timestamps are UTC text as written by SQLite."""

    id: int
    content: str
    memory_type: str
    importance: int
    is_permanent: bool
    created_at: str
    updated_at: str


COLUMNS = ", ".join(field.name for field in fields(Memory))
# Timestamps only resolve to one second, so the id settles ties.
ORDER = "ORDER BY importance DESC, created_at DESC, id DESC"


def _to_memory(row) -> Memory:
    values = {field.name: row[field.name] for field in fields(Memory)}
    values["is_permanent"] = bool(values["is_permanent"])
    return Memory(**values)


def _require_text(content: str) -> None:
    if not content.strip():
        raise ValueError("Memory content must not be blank.")


class MemoryStore:
    """Memories kept in a database, most important and newest first."""

    def __init__(self, database: Database, embedder: Embedder | None = None) -> None:
        self.database = database
        # LocalEmbedder loads nothing until it is first asked to embed.
        self.embedder = embedder or LocalEmbedder()

    def add(
        self,
        content: str,
        memory_type: str = "general",
        importance: int = 1,
        is_permanent: bool = False,
    ) -> int:
        """Save a memory and return its id."""
        _require_text(content)
        with self.database.connect() as connection:
            return connection.execute(
                "INSERT INTO memories (content, memory_type, importance, is_permanent) "
                "VALUES (?, ?, ?, ?)",
                (content, memory_type, importance, is_permanent),
            ).lastrowid

    def all(
        self, minimum_importance: int | None = None, permanent_only: bool = False
    ) -> list[Memory]:
        """List memories, optionally only important or permanent ones."""
        return self._select(
            "(:minimum IS NULL OR importance >= :minimum) AND (NOT :permanent OR is_permanent = 1)",
            {"minimum": minimum_importance, "permanent": permanent_only},
        )

    def search_text(self, term: str) -> list[Memory]:
        """List memories containing the term, ignoring ASCII case."""
        # instr, unlike LIKE, has no wildcard characters.
        return self._select("instr(lower(content), lower(?)) > 0", (term,))

    def search_meaning(self, query: str, limit: int = 5) -> list[tuple[Memory, float]]:
        """Return the memories closest in meaning to the query, with their scores.

        Raises:
            EmbeddingUnavailableError: The model is needed but cannot be loaded.
        """
        with self.database.connect() as connection:
            rows = connection.execute(f"SELECT {COLUMNS}, embedding FROM memories {ORDER}")
            rows = rows.fetchall()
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

    def update(self, memory_id: int, content: str) -> bool:
        """Replace a memory's content. Returns False if there is no such memory."""
        _require_text(content)
        with self.database.connect() as connection:
            # The old embedding no longer matches; the next meaning search remakes it.
            cursor = connection.execute(
                "UPDATE memories SET content = ?, embedding = NULL, "
                "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (content, memory_id),
            )
            return cursor.rowcount > 0

    def delete(self, memory_id: int, include_permanent: bool = False) -> bool:
        """Delete a memory. Returns False if it is missing or protected as permanent."""
        with self.database.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM memories WHERE id = ? AND (? OR is_permanent IS NOT 1)",
                (memory_id, include_permanent),
            )
            return cursor.rowcount > 0

    def _select(self, condition: str, parameters: tuple | dict) -> list[Memory]:
        with self.database.connect() as connection:
            rows = connection.execute(
                f"SELECT {COLUMNS} FROM memories WHERE {condition} {ORDER}", parameters
            )
            return [_to_memory(row) for row in rows]
