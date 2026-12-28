"""How Mavis talks when nothing is at stake, read from ``manner.toml``."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from mavis.errors import StartupError

MANNER_FILE = Path(__file__).with_name("manner.toml")


@dataclass(frozen=True, slots=True)
class Manner:
    """Mavis's own words. "{name}" stands for a comma and what to call the person.

    ``tone`` is never shown. It tells the language model how to sound.
    """

    greeting: str
    goodbye: str
    introduction: str
    help: str
    tone: str


def load_manner(path: Path = MANNER_FILE) -> Manner:
    """Read and check the file.

    Raises:
        StartupError: It cannot be read, or something in it is missing, misspelt or empty.
    """
    try:
        lines = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise StartupError(f"I cannot read {path.name}: {error}") from error

    names = [field.name for field in fields(Manner)]
    if unknown := lines.keys() - set(names):
        raise StartupError(
            f"{path.name} has {min(unknown)!r} in it. It can only have {', '.join(names)}."
        )
    for name in names:
        line = lines.get(name)
        if not isinstance(line, str) or not line.strip():
            raise StartupError(f"{path.name} needs some words in quotes for {name!r}.")
        if re.search(r"[{}]", line.replace("{name}", "")):
            raise StartupError(f"In {path.name}, {name!r} can only have {{name}} in braces.")
    return Manner(**lines)
