"""Keeps the words of chosen documents in the database, for one person at a time."""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from mavis.database import Database
from mavis.documents.reading import PlaceTooBigError, Stamp, find_files, read_passages
from mavis.documents.results import Found, Passage, Place

# Made when first needed and not in the upgrades, so Mavis still starts without FTS5.
SEARCH_TABLE = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS document_passages USING fts5(text, file_id UNINDEXED)"
)
MOST_PASSAGES = 5


class SearchUnavailableError(Exception):
    """Raised when this computer's SQLite has no word search."""


@dataclass(frozen=True, slots=True)
class _Changes:
    """What is different in a place since it was last read."""

    was_read: bool  # False if the place is missing, too big or cannot be opened
    gone: Sequence[int]
    new: Sequence[tuple[str, Stamp, list[str]]]


class DocumentIndex:
    """Each person's places, their files and the searchable passages.

    Files are always read before the database is opened for writing, so that a slow drive never
    holds up a reminder.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def check(self) -> None:
        """Make sure documents can be searched here.

        Raises:
            SearchUnavailableError: This SQLite has no FTS5.
        """
        with self._searching():
            pass

    def places(self, member: str) -> tuple[Place, ...]:
        """Return a person's places in the order they were added."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT p.id, p.path, COUNT(f.id) AS files FROM document_places AS p "
                "LEFT JOIN document_files AS f ON f.place_id = p.id AND f.has_words "
                "WHERE p.member_id = ? GROUP BY p.id ORDER BY p.id",
                (member,),
            ).fetchall()
        return tuple(Place(row["id"], Path(row["path"]), row["files"]) for row in rows)

    def add(self, member: str, place: Path) -> bool:
        """Keep the words of a resolved file or folder that this person has not added yet.

        Returns:
            False if it cannot be read now, and nothing was kept.

        Raises:
            SearchUnavailableError: This SQLite has no FTS5.
        """
        changes = _changes_in(place, known={})
        if not changes.was_read:
            return False
        with self._searching() as connection:
            added = connection.execute(
                "INSERT INTO document_places (member_id, path) VALUES (?, ?)", (member, str(place))
            )
            _keep(connection, added.lastrowid, changes)
        return True

    def search(self, member: str, query: str) -> Found:
        """Bring this person's places up to date, then find the passages that match best.

        Passages with every word come first; if there are none, passages with any word.

        Raises:
            SearchUnavailableError: This SQLite has no FTS5.
        """
        # Quoting each word means nothing typed is read as search syntax.
        words = [
            '"' + word.replace('"', '""') + '"'
            for word in query.replace("\0", " ").split()
            if any(character.isalnum() for character in word)
        ]
        changes = {
            place: _changes_in(place.path, self._known_files(place.id))
            for place in self.places(member)
        }
        unread = [place for place, change in changes.items() if not change.was_read]
        gone = [file_id for change in changes.values() for file_id in change.gone]
        rows: list[sqlite3.Row] = []
        with self._searching(erasing=bool(gone)) as connection:
            _forget(connection, gone)
            for place, change in changes.items():
                _keep(connection, place.id, change)
            for joined in (" ", " OR ") if words else ():
                rows = connection.execute(
                    "SELECT s.text, f.path FROM document_passages AS s "
                    "JOIN document_files AS f ON f.id = s.file_id "
                    "JOIN document_places AS p ON p.id = f.place_id "
                    "WHERE document_passages MATCH ? AND p.member_id = ? "
                    f"AND p.id NOT IN ({_marks(unread)}) "
                    "ORDER BY bm25(document_passages) LIMIT ?",
                    (joined.join(words), member, *(place.id for place in unread), MOST_PASSAGES),
                ).fetchall()
                if rows:
                    break
        passages = tuple(Passage(row["text"], row["path"]) for row in rows)
        return Found(passages, tuple(place.path for place in unread))

    def remove(self, member: str, place_id: int) -> bool:
        """Delete a place and every trace of its words. Return False if this person has none.

        Raises:
            SearchUnavailableError: This SQLite has no FTS5.
        """
        files = self._known_files(place_id)
        with self._searching(erasing=True) as connection:
            removed = connection.execute(
                "DELETE FROM document_places WHERE id = ? AND member_id = ?", (place_id, member)
            ).rowcount
            if removed:
                _forget(connection, [file_id for file_id, _ in files.values()])
        return bool(removed)

    def _known_files(self, place_id: int) -> dict[str, tuple[int, Stamp]]:
        """Return the id and stamp of each file that was read, by its path in the place."""
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT id, path, size, modified FROM document_files WHERE place_id = ?",
                (place_id,),
            ).fetchall()
        return {row["path"]: (row["id"], (row["size"], row["modified"])) for row in rows}

    @contextmanager
    def _searching(self, *, erasing: bool = False) -> Iterator[sqlite3.Connection]:
        """Open a transaction in which the search table exists."""
        opened = self._database.erasing() if erasing else self._database.connect()
        try:
            with opened as connection:
                connection.execute(SEARCH_TABLE)
                yield connection
        except sqlite3.OperationalError as error:
            if "no such module" not in str(error):
                raise
            raise SearchUnavailableError from error


def _changes_in(place: Path, known: Mapping[str, tuple[int, Stamp]]) -> _Changes:
    """Read what is new or changed in a place, if it can be read now."""
    try:
        found = find_files(place)
    except PlaceTooBigError:
        found = None
    if found is None:
        gone = [file_id for file_id, _ in known.values()] if _was_deleted(place) else []
        return _Changes(was_read=False, gone=gone, new=[])
    gone = [file_id for path, (file_id, stamp) in known.items() if found.get(path) != stamp]
    folder = place.parent if place.is_file() else place
    new = []
    for path, stamp in found.items():
        if path in known and known[path][1] == stamp:
            continue
        # A file that cannot be opened is not recorded, so it is tried again next time.
        with suppress(OSError):
            new.append((path, stamp, read_passages(folder / path)))
    return _Changes(was_read=True, gone=gone, new=new)


def _was_deleted(place: Path) -> bool:
    """Whether a place has gone from a folder that is still there, unlike an unplugged drive."""
    try:
        return place.parent.is_dir() and not place.exists()
    except OSError:
        return False


def _keep(connection: sqlite3.Connection, place_id: int, changes: _Changes) -> None:
    """Save the files that were read, and their passages."""
    for path, stamp, passages in changes.new:
        file_id = connection.execute(
            "INSERT INTO document_files (place_id, path, size, modified, has_words) "
            "VALUES (?, ?, ?, ?, ?)",
            (place_id, path, *stamp, bool(passages)),
        ).lastrowid
        connection.executemany(
            "INSERT INTO document_passages (text, file_id) VALUES (?, ?)",
            [(passage, file_id) for passage in passages],
        )


def _forget(connection: sqlite3.Connection, file_ids: Collection[int]) -> None:
    """Delete files and every trace of their words."""
    if not file_ids:
        return
    ids = tuple(file_ids)
    marks = _marks(ids)
    connection.execute(f"DELETE FROM document_passages WHERE file_id IN ({marks})", ids)
    connection.execute(f"DELETE FROM document_files WHERE id IN ({marks})", ids)
    # FTS5 only marks words as deleted, and may keep the start of one as a signpost between its
    # pages. Building the index again from what is left removes both.
    connection.execute("INSERT INTO document_passages (document_passages) VALUES ('rebuild')")


def _marks(values: Collection[object]) -> str:
    return ", ".join("?" * len(values))
