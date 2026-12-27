"""What the document index gives back, and how it is made safe to show."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

# Control characters, which can drive a terminal, and marks that reorder text on screen.
_UNPRINTABLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


@dataclass(frozen=True, slots=True)
class Place:
    """A file or folder that someone added, and how many of its files have words."""

    id: int
    path: Path
    files: int


@dataclass(frozen=True, slots=True)
class Passage:
    """A paragraph, and its file's path relative to the place."""

    text: str
    file: str


@dataclass(frozen=True, slots=True)
class Found:
    """The best passages, and the places that could not be read to search them."""

    passages: tuple[Passage, ...]
    unread: tuple[Path, ...]


def printable(text: str) -> str:
    """Return one line that is safe to print."""
    return _UNPRINTABLE.sub("", " ".join(text.replace("\t", " ").splitlines()))


def quoted(passages: Sequence[Passage]) -> Iterator[str]:
    """Yield each passage with every line marked as a quotation, then its file."""
    for passage in passages:
        yield from (f"> {printable(line)}" for line in passage.text.splitlines())
        yield f"  {printable(passage.file)}"
