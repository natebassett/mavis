"""What the document index gives back, and how it is made safe to show."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from textwrap import wrap
from unicodedata import east_asian_width

# Control characters, which can drive a terminal, and marks that reorder text on screen.
_UNPRINTABLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# With its mark, a quoted row still fits a terminal of the usual 80 columns.
_WIDTH = 76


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
    """Yield each passage with every line marked as a quotation, then its file.

    Lines are wrapped here, with gaps closed up. If the terminal wrapped them, the text could
    begin a row of its own, without a mark, and pass for something Mavis said.
    """
    for passage in passages:
        for line in passage.text.splitlines():
            yield from (f"> {row}" for row in _rows(_without_gaps(line)))
        yield f"  {_without_gaps(passage.file)}"


def _rows(line: str) -> list[str]:
    """Wrap a line so that no row is wider than the usual terminal."""
    # Chinese, Japanese and Korean characters and most emoji take up two columns each.
    has_wide = any(east_asian_width(character) in {"W", "F"} for character in line)
    return wrap(line, _WIDTH // 2 if has_wide else _WIDTH)


def _without_gaps(text: str) -> str:
    return " ".join(printable(text).split())
