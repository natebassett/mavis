"""Stops a language model from telling the user something it cannot have done or cannot know.

A model only writes words. "I have locked the door" would be believed, although nothing happened
and nobody looked. Mavis's own code reports real results, so they never pass through here.
"""

from __future__ import annotations

import re

from mavis.language.contracts import Clarification, Output, Reply

NOTHING_CHANGED = (
    "That message did not change anything. If you want something done, just ask me for it."
)
NOTE = "(I have not changed or checked anything just now.)"

_HOME = r"(?:lights?|lamps?|switch|coffee|machine|doors?|locks?|sensor|temperature|heating)"
_PLACE = r"(?:room|kitchen|bedroom|lounge|house|home|here|outside|temperature|sensor)"
_STATE = r"(?:on|off|locked|unlocked|dimmed|secure|running)"
# How a lit room looks, which a model can claim to have changed or to see.
_LOOK = r"(?:lit(?: up)?|glowing|bright(?:er)?|dark(?:er)?|dim(?:mer)?)"
_ACT = (
    r"(?:turn|switch|sett?|dimm?|brighten|lock|unlock|start|stopp?|check|chang|adjust|activat|"
    r"remind|remember|sav|add|schedul|wait|send|sent|order|book|call|let you know|tell you|"
    r"keep an eye|delet|eras|remov|clear|wip|cancell?|forg[eo]t(?:ten)?)"
    r"(?:e|ed|ing)?"
)
# Each one is matched against a single sentence.
_ACTED = re.compile(
    # "I'll turn", "I've gone ahead and turned", "let me turn", but not "I can turn".
    rf"\b(?:i(?:'ll|'ve|'m| will| have| am| just)?|let me)(?! (?:can|could|not|never|do not)\b)"
    rf"(?: (?!not\b|can|could)[\w']+){{0,4}}? {_ACT}\b|"
    # "I've made the living room brighter", "I'll put the lamp on".
    r"\b(?:i(?:'ll|'ve|'m| will| have| am| just)?|let me)(?: (?:have|just|now|gone ahead and))*"
    rf" (?:(?:made|make|making)\b.*\b{_LOOK}|(?:put|putting)\b.*\b{_HOME} (?:on|off))\b|"
    # "Turning it off now", "Locked the door", "Done".
    r"^(?:done|forgotten|(?:turn|switch|dimm|lock|unlock|delet|eras|remov|cancell?)(?:ed|ing)|"
    r"sett?ing)\b"
    r"(?=$|[.!,]| (?:it|that|them|the|your|on|off|now)\b)|"
    r"\b(?:has|have|(?:it|that)'s) been \w+|\b(?:reminder|timer|alarm) is\b|"
    r"\b(?:is|are|'s|'re)(?: now| all)? (?:gone|deleted|erased|removed|forgotten|cancell?ed)\b",
    re.IGNORECASE,
)
_STATED = re.compile(
    rf"\b{_HOME}\b.*?(?: (?:is|are)|'s)\b(?: [\w']+)? {_STATE}\b|"
    rf"\b(?:it|they|that|everything)(?: is| are|'s|'re)(?: [\w']+)? {_STATE}\b|"
    rf"\b(?:{_HOME}|{_PLACE}|one)(?: is| are|'s)(?: [\w']+)? {_LOOK}\b|"
    rf"\b{_PLACE}\b.*\d ?(?:degrees|°)|\d ?(?:degrees|°).*\b{_PLACE}\b|"
    r"\btemperature (?:is|reads)\b|\bthere(?: is|'s) (?:no|some|any)? ?(?:movement|motion)\b",
    re.IGNORECASE,
)
_ABOUT_HOME = re.compile(rf"\b(?:{_HOME}|{_ACT}|locked|unlocked)\b", re.IGNORECASE)
# "Sure, turning it off" claims the same as "Turning it off", and "ask me whether the light is on"
# does not say that it is.
_OPENING = re.compile(
    r"^(?:(?:ok|okay|sure|right|yes|understood|of course)\b[,!. ]*)+", re.IGNORECASE
)
_CONDITION = re.compile(r"\b(?:if|whether|when)\b[^,.;!?]*", re.IGNORECASE)


def make_honest(output: Output | None) -> Output | None:
    """Return a model's answer without anything it claims to have done or to know.

    Reading the home needs an action, so a plain reply about it always says nothing was checked.
    """
    if isinstance(output, Clarification):
        sentences = _split(output.question)
        if any(map(_says_it_acted, sentences)):
            return Reply(NOTHING_CHANGED)
        if not any(map(_says_how_it_is, sentences)):
            return output
        # "The door is unlocked. Shall I lock it?" is a fair question after an unchecked claim.
        asked = " ".join(sentence for sentence in sentences if sentence.endswith("?"))
        return Clarification(asked) if asked else Reply(NOTHING_CHANGED)
    if isinstance(output, Reply):
        sentences = _split(output.text)
        if any(_says_it_acted(sentence) or _says_how_it_is(sentence) for sentence in sentences):
            return Reply(NOTHING_CHANGED)
        if _ABOUT_HOME.search(output.text):
            return Reply(f"{output.text}\n{NOTE}")
    return output


def _split(text: str) -> list[str]:
    """Return the sentences, each without what does not matter to whether it is a claim."""
    text = text.replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")
    return [_CONDITION.sub("", _OPENING.sub("", part)) for part in re.split(r"(?<=[.!?])\s+", text)]


def _says_it_acted(sentence: str) -> bool:
    return not sentence.endswith("?") and bool(_ACTED.search(sentence))


def _says_how_it_is(sentence: str) -> bool:
    return not sentence.endswith("?") and bool(_STATED.search(sentence))
