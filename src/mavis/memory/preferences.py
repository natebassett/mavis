"""The few settings each person can choose, and the rules their values must follow."""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC
from enum import StrEnum

from mavis.clock import Clock, system_clock
from mavis.database import Database

_LONGEST_NAME = 40
# Besides letters: what else a name may contain.
_IN_NAMES = frozenset(" -'\N{RIGHT SINGLE QUOTATION MARK}.")
_DIM_LEVEL = re.compile(r"([0-9]{1,3})(?: *%| percent)?")


class Preference(StrEnum):
    """Every setting there is. None of them may affect what is allowed or needs approval."""

    NAME = "name"
    DIM_LEVEL = "usual dim level"


class PreferenceError(ValueError):
    """A value that cannot be used. The message is a reply and does not repeat the value."""


def _name(value: str) -> str:
    name = " ".join(unicodedata.normalize("NFC", value).split())
    # Marks count as letters, because many languages write vowels and accents with them.
    kinds = [unicodedata.category(character)[0] for character in name]
    allowed = all(kind in "LM" or char in _IN_NAMES for char, kind in zip(name, kinds, strict=True))
    if not ("L" in kinds and len(name) <= _LONGEST_NAME and allowed):
        raise PreferenceError(
            f"A name can be up to {_LONGEST_NAME} characters: letters, spaces, hyphens, "
            "apostrophes and full stops."
        )
    return name


def _dim_level(value: str) -> str:
    match = _DIM_LEVEL.fullmatch(value.strip())
    if not (match and 1 <= int(match[1]) <= 100):
        raise PreferenceError("A usual dim level is a whole number from 1 to 100.")
    return str(int(match[1]))


_CHECKS = {Preference.NAME: _name, Preference.DIM_LEVEL: _dim_level}


def tidy_value(key: str, value: str) -> str:
    """Return a value in the form it is saved in.

    Raises:
        PreferenceError: The value is not allowed for this preference.
        ValueError: There is no such preference.
    """
    return _CHECKS[_known(key)](value)


def _known(key: str) -> Preference:
    # The key is left out of the error, because it could be something a person typed.
    if key not in _CHECKS:
        raise ValueError("There is no such preference.")
    return Preference(key)


class PreferenceStore:
    """Each person's preferences, kept in a database."""

    def __init__(self, database: Database, *, clock: Clock = system_clock) -> None:
        self.database = database
        self._clock = clock

    def set(self, member_id: str, key: str, value: str) -> str:
        """Save a preference over any earlier value, and return it as saved.

        Raises:
            PreferenceError: The value is not allowed for this preference.
            ValueError: There is no such preference.
        """
        value = tidy_value(key, value)
        now = f"{self._clock().astimezone(UTC):%Y-%m-%d %H:%M:%S}"
        is_new = self._saved(member_id, key) is None
        with self.database.connect() if is_new else self.database.erasing() as connection:
            connection.execute(
                "INSERT INTO preferences VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(member_id, preference_key) DO UPDATE SET "
                "preference_value = excluded.preference_value, updated_at = excluded.updated_at",
                (member_id, key, value, now, now),
            )
        return value

    def get(self, member_id: str, key: str) -> str | None:
        """Return a preference's value, or None if it is not set or is no longer allowed.

        Raises:
            ValueError: There is no such preference.
        """
        value = self._saved(member_id, _known(key))
        try:
            return None if value is None else tidy_value(key, value)
        except PreferenceError:
            return None

    def _saved(self, member_id: str, key: str) -> str | None:
        """Return the value in the database, even one that is no longer allowed."""
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT preference_value FROM preferences "
                "WHERE member_id = ? AND preference_key = ?",
                (member_id, key),
            ).fetchone()
        return row["preference_value"] if row else None

    def erase(self, member_id: str, *keys: str) -> None:
        """Erase these preferences together, if they are set.

        Raises:
            ValueError: There is no such preference.
        """
        chosen = [(member_id, _known(key)) for key in keys]
        with self.database.erasing() as connection:
            connection.executemany(
                "DELETE FROM preferences WHERE member_id = ? AND preference_key = ?", chosen
            )
