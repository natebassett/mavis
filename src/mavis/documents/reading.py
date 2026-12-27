"""Finds the text files inside a chosen place, and reads them as passages."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path

SUFFIXES = frozenset({".txt", ".md", ".markdown"})
# Notes are small. Anything bigger is more likely a log or an export, and slow to read.
MOST_BYTES = 2 * 1024 * 1024
# Every search looks through a place again. This is enough for years of notes, and stops someone
# choosing a whole drive by mistake.
MOST_FILES = 5000
MOST_TEXT_BYTES = 50 * 1024 * 1024
# About a screen's worth of a paragraph.
PASSAGE_LENGTH = 500

# A file's size and modification time: if either differs, it is read again.
Stamp = tuple[int, int]


class PlaceTooBigError(Exception):
    """Raised for a place with more files or more text than Mavis looks through."""


def find_files(place: Path) -> dict[str, Stamp] | None:
    """Return the text files in a resolved file or folder, or None if it is not there now.

    Keys are paths relative to the folder, or the name if the place is one file. Hidden files,
    links, files over 2 MB and anything that leads outside the place are left out.

    Raises:
        PlaceTooBigError: It has too many files of any kind, or too much text.
    """
    try:
        # A place that has been swapped for a link is no longer the one that was chosen.
        if place.resolve(strict=True) != place:
            return None
        if place.is_file():
            stamp = _stamp(place, place)
            return {place.name: stamp} if stamp else {}
        # Fails for a folder that cannot be opened, which os.walk would report as empty.
        with os.scandir(place):
            pass
    except OSError:
        return None
    found: dict[str, Stamp] = {}
    for number, path in enumerate(_walk(place), 1):
        if number > MOST_FILES:
            raise PlaceTooBigError
        if stamp := _stamp(path, place):
            found[path.relative_to(place).as_posix()] = stamp
    if sum(size for size, _ in found.values()) > MOST_TEXT_BYTES:
        raise PlaceTooBigError
    return found


def full_path(typed: str) -> Path | None:
    """Return the real location of a typed full path, or None for anything else.

    It may be in quotes or start with "~", and it need not exist.
    """
    quoted = re.fullmatch(r"([\"'])(.*)\1", typed.strip())
    try:
        path = Path(quoted[2] if quoted else typed.strip()).expanduser()
        return path.resolve() if path.is_absolute() else None
    except (OSError, RuntimeError, ValueError):
        return None


def read_passages(path: Path) -> list[str]:
    """Return a file's paragraphs, cut to size. A binary or oversized file has none.

    Raises:
        OSError: The file cannot be read.
    """
    with path.open("rb") as file:
        data = file.read(MOST_BYTES + 1)
    if len(data) > MOST_BYTES or b"\0" in data:
        return []
    text = "\n".join(data.decode("utf-8-sig", errors="replace").splitlines())
    return [
        piece
        for paragraph in re.split(r"\n\s*\n", text)
        if paragraph.strip()
        for piece in _cut(paragraph.strip("\n").rstrip())
    ]


def is_text(path: Path) -> bool:
    """Whether a file can be read and has words to search."""
    try:
        return bool(read_passages(path))
    except OSError:
        return False


def _walk(folder: Path) -> Iterator[Path]:
    """Yield every visible file, never going through a link, so there are no loops either."""
    for parent, folders, files in os.walk(folder):
        folders[:] = sorted(
            name
            for name in folders
            if not name.startswith(".") and not _is_link(Path(parent, name))
        )
        yield from (Path(parent, name) for name in sorted(files))


def _is_link(path: Path) -> bool:
    return path.is_symlink() or os.path.isjunction(path)


def _stamp(path: Path, place: Path) -> Stamp | None:
    """Return the stamp of a file that may be read, or None."""
    if path.name.startswith(".") or path.suffix.lower() not in SUFFIXES or _is_link(path):
        return None
    try:
        if not path.resolve(strict=True).is_relative_to(place) or not path.is_file():
            return None
        status = path.stat()
    except OSError:
        return None
    return (status.st_size, status.st_mtime_ns) if status.st_size <= MOST_BYTES else None


def _cut(paragraph: str) -> Iterator[str]:
    """Cut a long paragraph at word boundaries, or mid-word if there are none."""
    while len(paragraph) > PASSAGE_LENGTH:
        spaces = [m.start() for m in re.finditer(r"\s", paragraph[: PASSAGE_LENGTH + 1])]
        end = spaces[-1] if spaces and spaces[-1] > 0 else PASSAGE_LENGTH
        yield paragraph[:end].rstrip()
        paragraph = paragraph[end:].lstrip()
    if paragraph:
        yield paragraph
