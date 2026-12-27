"""Sets, shows and resets each person's preferences in conversation."""

from __future__ import annotations

import re

from mavis.capabilities import Requester
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic, exact
from mavis.memory import Preference, PreferenceError, PreferenceStore, tidy_value

# Greetings and courtesies around a request. They are removed here, because the usual cleaning
# lowers the case and splits hyphens, which would spoil a name.
_LEAD = re.compile(
    r"^(?:(?:hi|hey|hello|ok|okay|mavis|please|(?:can|could|would|will) you|just|now)[ ,]+)+",
    re.IGNORECASE,
)
_TAIL = re.compile(
    r"(?:[ ,]+(?:please|thanks|thank you|mavis|from now on)|[ ,.!])+$", re.IGNORECASE
)

_CALL_ME = re.compile(r"call me (?P<value>.+)", re.IGNORECASE)
_STOP_CALLING_ME = re.compile(r"stop calling me(?: (?P<value>.+))?", re.IGNORECASE)
_DIM_LEVEL = re.compile(
    r"(?:(?:set )?my usual dim level (?:is|to)|when i say dim,? use) (?P<value>.+)",
    re.IGNORECASE,
)
_BY_KEY = re.compile(
    r"(?P<verb>set|reset) (?:my |the )?preference (?P<key>.+?)(?: to (?P<value>.+))?",
    re.IGNORECASE,
)
# A name never holds one of these, so "call me a taxi" or "call me when dinner is ready" is not
# about names. Refusing a real name is better than saving a wrong one.
_NOT_IN_A_NAME = frozenset(
    """a about after again an and any anything as asap at back before by crazy down every first
    for from he her his i if immediately in is it later maybe me midnight my never next no noon
    not now off old on once or our out over right she silly so some something soon that the
    their these they this those till to today tomorrow tonight until up urgently we what
    whatever when whenever while with you your morning afternoon evening night weekend monday
    tuesday wednesday thursday friday saturday sunday""".split()
)


class PreferenceTalk(Topic):
    """Everything someone can say about their preferences."""

    about = re.compile(r"\b(?:call(?:ing)? me|preferences?|dim level)\b")

    def __init__(self, preferences: PreferenceStore, gate: SaveGate) -> None:
        self._preferences = preferences
        self._gate = gate
        self.commands = exact(
            {
                "preferences|my preferences|what are my preferences": self._list,
                "reset my name|forget my name": lambda person: self._reset(person, Preference.NAME),
                "reset my usual dim level": lambda person: self._reset(
                    person, Preference.DIM_LEVEL
                ),
                "reset my preferences": lambda person: self._reset(person, *Preference),
            }
        )

    def answer(self, text: str, requester: Requester) -> str | None:
        """Set or reset a preference, if that is what the message asks for."""
        # A question never changes anything.
        if "?" in text:
            return None
        request = _TAIL.sub("", _LEAD.sub("", text))
        if match := _CALL_ME.fullmatch(request):
            return self._call(match["value"], requester)
        if match := _STOP_CALLING_ME.fullmatch(request):
            if match["value"] and not _could_be_a_name(match["value"]):
                return None
            return self._reset(requester, Preference.NAME)
        if match := _DIM_LEVEL.fullmatch(request):
            return self._set(Preference.DIM_LEVEL, match["value"], requester)
        if match := _BY_KEY.fullmatch(request):
            return self._by_key(match["verb"].lower(), match["key"], match["value"], requester)
        return None

    def name_of(self, requester: Requester) -> str | None:
        """Return what to call this person, or None if they have not said or may not be known."""
        return self._value(requester, Preference.NAME)

    def dim_level_of(self, requester: Requester) -> int | None:
        """Return this person's usual dim level, or None if there is none to use."""
        level = self._value(requester, Preference.DIM_LEVEL)
        return int(level) if level else None

    def _value(self, requester: Requester, key: Preference) -> str | None:
        if self._gate.not_for(requester):
            return None
        return self._preferences.get(requester.known_member_id, key)

    def _call(self, name: str, requester: Requester) -> str | None:
        if not _could_be_a_name(name):
            return None
        return self._set(Preference.NAME, name, requester)

    def _by_key(self, verb: str, key: str, value: str | None, requester: Requester) -> str | None:
        key = key.lower()
        if key not in set(Preference):
            if reason := self._gate.not_for(requester):
                return reason
            names = " and ".join(Preference)
            return f"I have no preference called {key}. There are two: {names}."
        if verb == "reset":
            return None if value else self._reset(requester, Preference(key))
        return self._set(Preference(key), value, requester) if value else None

    def _set(self, key: Preference, value: str, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        try:
            value = tidy_value(key, value)
        except PreferenceError as error:
            return str(error)
        if key is Preference.NAME:
            promise = f"call you {value}"
        else:
            promise = f"dim lights to {value}% unless you say how bright"

        def save() -> str:
            self._preferences.set(requester.known_member_id, key, value)
            # A name may end with its own full stop.
            return f"I will {promise.removesuffix('.')}."

        return self._gate.save(requester, promise, save)

    def _reset(self, requester: Requester, *keys: Preference) -> str:
        what = "preferences" if len(keys) > 1 else keys[0]

        def reset() -> str:
            for key in keys:
                self._preferences.delete(requester.known_member_id, key)
            return f"I have reset your {what}."

        return self._gate.save(requester, f"reset your {what}", reset, verb="reset")

    def _list(self, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        level = self.dim_level_of(requester)
        return "\n".join(
            [
                "Your preferences:",
                f"  name: {self.name_of(requester) or 'not set'}",
                f"  usual dim level: {f'{level}%' if level else 'not set'}",
                "Change them with 'call me Sam' or 'my usual dim level is 30', or say "
                "'reset my preferences'.",
            ]
        )


def _could_be_a_name(words: str) -> bool:
    return not _NOT_IN_A_NAME.intersection(word.strip(".,'") for word in words.lower().split())
