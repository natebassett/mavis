"""Understands typed home commands by fixed rules, so Mavis is useful before it has a model.

The whole message must be a command. One that only contains a command, such as "she said unlock
the door" or "unlock the door at nine", never leads to a change.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from mavis.home import Device, DeviceType, Home, Scene
from mavis.language.contracts import ActionProposal, Clarification, Output, Prompt, Reply

NOT_LATER = "I can only act right now, not later or on a condition. Nothing was changed."

_LEAD = re.compile(
    r"(?:hi|hey|hello|ok|okay|mavis|please|(?:can|could|would|will) you|"
    r"i want you to|i'd like you to|just|now)(?:[ ,]+|$)"
)
_TAIL = re.compile(r"(?:^|[ ,]+)(?:please|thanks|thank you|now|for me|mavis)$")
_ENDING = " ,.;:!?…"
_FILLER = frozenset("the my a an that this one in of here it them".split())
_WORDS_FOR_TYPE = {
    DeviceType.LIGHT: "light lights lamp lamps",
    DeviceType.SWITCH: "switch plug",
    DeviceType.LOCK: "lock door front",
    DeviceType.SENSOR: "sensor temperature motion",
}

_NEGATION = re.compile(r"\b(?:don't|dont|do not|never|no need to)\b")
_UNIT = r"(?:second|minute|hour|day|week|month|sec|min|hr)s?"
_TIME = re.compile(
    r"\b(?:if|when|whenever|unless|until|till|after|before|later|soon|tonight|tomorrow|noon|"
    r"midnight|next time|every (?:\w+day|day|night|morning|afternoon|evening|week|hour)|"
    r"in the (?:morning|afternoon|evening)|(?:in|for) \d+$|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|"
    rf"(?:\d+|an?|half an|a few|a couple of) {_UNIT}|\d+(?::\d+)? *(?:am|pm)|at \d+:\d+)\b|"
    # "At 9" is a time, but "at 9%" and "at 35" are a brightness.
    r"\bat [+-]?(?:[1-9]|1\d|2[0-4])(?!\d| *%| percent)"
)
_SEVERAL = re.compile(r"\b(?:all|every|both|everything|each)\b")
_JOIN = re.compile(r",? (?:and then|and|then) |, ")
# Words that show a message is about the home even when it is not a command Mavis can follow.
_HOME_VERB = re.compile(
    r"\b(?:turn|switch|dim|brighten|lock|unlock)\b|^(?:set|put|change|start|apply|activate)\b"
)
_QUESTION = re.compile(r"(?:what|when|who|why|how|is|are|do|did|does|should)\b")
_POLITE_REQUEST = re.compile(r"\b(?:can|could|will|would) you\b", re.IGNORECASE)
_SCENE_REQUEST = re.compile(r"(?:apply|start|activate|run|set|use|do|it's|turn on) (.+)")
_NUMBER = r"(?P<number>[+-]?\d{1,9})(?: *%| percent)?"
_X = r"(?P<target>.+?)"
_IN_X = r"(?: in (?P<target>.+))?"
_COMMANDS = tuple(
    (action, re.compile(pattern))
    for action, pattern in (
        ("set-brightness", rf"set (?:the )?brightness of {_X} to {_NUMBER}"),
        (
            "set-brightness",
            rf"(?:dim|brighten)(?: {_X})?(?: brightness)? (?:to|at) {_NUMBER}",
        ),
        (
            "set-brightness",
            # "Set the living room to 20" could be a temperature, so a light must be mentioned.
            r"(?=.*(?:brightness|light|lamp|%|percent))"
            r"(?:set|change|turn(?! (?:on|off)\b)(?: up| down)?)"
            rf"(?: {_X})?(?: brightness)? (?:to|at) {_NUMBER}",
        ),
        ("set-brightness", rf"dim(?: {_X})? {_NUMBER}"),
        ("set-brightness", rf"(?:dim|brighten|turn (?:up|down))(?: {_X})?"),
        ("set-brightness", rf"turn {_X} (?:up|down)"),
        ("set-power", rf"(?:turn|switch|put) (?P<power>on|off)(?: {_X})?"),
        ("set-power", rf"(?:turn|switch|put) {_X} (?P<power>on|off)"),
        ("set-lock-state", rf"(?P<lock>lock|unlock)(?: {_X})?"),
        ("read-state", rf"(?:is|are) {_X} (?:on|off|locked|unlocked)"),
        ("read-state", rf"(?:what is|what's) (?:the )?(?:state|status|brightness) of {_X}"),
        ("read-state", rf"(?:check|how bright is|status of)(?: {_X})?"),
        ("read-state", rf"(?:is there )?(?:any )?(?P<sensor>motion){_IN_X}"),
        ("read-state", rf"(?:what is|what's) the (?P<sensor>temperature){_IN_X}"),
        ("read-state", rf"(?P<temperature>how (?:warm|hot|cold) is it){_IN_X}"),
    )
)
_OPEN_OR_CLOSE = re.compile(
    r"(?:open|close|shut) (?P<asked>.+)|(?:is|are) (?P<seen>.+) (?:open|closed|shut)"
)


@dataclass(frozen=True, slots=True)
class _Command:
    """A recognised command before its target has been matched to a device."""

    action: str
    target: str
    value: bool | int | None = None

    def propose(self, device: Device) -> ActionProposal:
        parameters: dict[str, str | bool | int] = {"device_id": device.device_id}
        if self.value is not None:
            field = {"set-power": "power", "set-brightness": "brightness"}.get(
                self.action, "locked"
            )
            parameters[field] = self.value
        return ActionProposal("home", self.action, parameters)


class PhraseProvider:
    """Answers typed commands about the devices and scenes of one home."""

    name = "built-in phrases"

    def __init__(self, home: Home, scenes: Iterable[Scene]) -> None:
        self._rooms = {room.room_id: _words(_normalise(room.name)) for room in home.rooms}
        self._devices = home.devices
        self._labels = {
            device.device_id: (
                _words(_normalise(device.name)),
                _words(_normalise(device.device_id)),
            )
            for device in home.devices
        }
        # Every word that may describe each device: its labels, its room and its type.
        self._vocabulary = {
            device.device_id: set().union(
                *self._labels[device.device_id],
                self._rooms[device.room_id],
                _WORDS_FOR_TYPE[device.device_type].split(),
            )
            for device in home.devices
        }
        scenes = tuple(scenes)
        self._scenes = {
            _normalise(label): scene.scene_id
            for scene in scenes
            for label in (scene.name, scene.scene_id)
        }
        self._scene_names = _join_names([scene.name for scene in scenes], "and") or "none"

    def respond(self, prompt: Prompt) -> Output | None:
        """Understand the message alone, or as an answer that completes an earlier command."""
        message = clean(prompt.message)
        alone = self._understand(message)
        changes = isinstance(alone, ActionProposal) and alone.action != "read-state"
        if changes and "?" in prompt.message and not _POLITE_REQUEST.search(prompt.message):
            return Reply("Was that a question? To make it happen, leave out the question mark.")
        if isinstance(alone, ActionProposal) or not prompt.earlier:
            return alone
        # Start from the first question, and drop the oldest messages if they do not lead here.
        earlier = [clean(text) for text in prompt.earlier]
        attempts = (self._complete(earlier[start:], message) for start in range(len(earlier)))
        return next(filter(None, attempts), alone)

    def _understand(self, message: str) -> Output | None:
        """Answer one message, checking every reason not to act before proposing anything."""
        command, scene_id = _parse(message), self._scene_in(message)
        mentions_scene = not _QUESTION.match(message) and any(
            re.search(rf"\b{re.escape(label)}\b", message) for label in self._scenes
        )
        if not (command or scene_id or mentions_scene or _HOME_VERB.search(message)):
            return self._explain_doors(message)

        if _NEGATION.search(message):
            return Reply("Nothing was changed.")
        if _TIME.search(message):
            return Reply(NOT_LATER)
        parts = _JOIN.split(message)
        if sum(_parse(part) is not None or part in self._scenes for part in parts) > 1:
            return Reply("One thing at a time, please. Nothing was changed.")
        if (command or scene_id) and _SEVERAL.search(message):
            return Reply(
                "I can only do one device at a time for now. "
                f"These scenes change several: {self._scene_names}."
            )
        if scene_id:
            return ActionProposal("home", "apply-scene", {"scene_id": scene_id})
        if _SCENE_REQUEST.fullmatch(message) and re.search(r"\bscene\b", message):
            return Reply(f"I do not know that scene. The scenes are: {self._scene_names}.")
        return self._resolve(command, self._devices) if command else None

    def _complete(self, earlier: Sequence[str], message: str) -> Output | None:
        """Fill in an unclear command from short answers, or return None if they do not fit.

        An answer may only name a device or give a number, so it can never change the command.
        """
        original, *answers = earlier
        command, devices = _parse(original), self._devices
        if command is None or not isinstance(self._understand(original), Clarification):
            return None
        known = set().union(*self._vocabulary.values())
        for answer in (*answers, message):
            number = re.fullmatch(_NUMBER, answer)
            if number and command.action == "set-brightness" and command.value is None:
                # "2" may mean the second choice, so it is a brightness only for a known device.
                if not _words(command.target) or len(self._matches(command, devices)) != 1:
                    return None
                command = replace(command, value=int(number["number"]))
                continue
            words = _words(answer)
            if not words or not words <= known or _parse(answer):
                return None
            if _words(command.target):
                devices = self._matches(command, devices)
            command = replace(command, target=answer)
        outcome = self._resolve(command, devices)
        return None if isinstance(outcome, Reply) else outcome

    def _resolve(self, command: _Command, devices: Sequence[Device]) -> Output:
        """Turn a command into a proposal, or ask for whatever is missing."""
        if not _words(command.target):
            return Clarification("Which device do you mean?")
        matches = self._matches(command, devices)
        if not matches:
            names = _join_names([device.name for device in self._devices], "and") or "none"
            return Reply(f'I cannot find "{command.target}". The devices are: {names}.')
        if len(matches) > 1:
            names = _join_names([device.name for device in matches], "or")
            return Clarification(f"Which one do you mean: {names}?")
        device = matches[0]
        if command.action == "set-brightness" and command.value is None:
            return Clarification(f"How bright should the {device.name} be, from 0 to 100?")
        return command.propose(device)

    def _matches(self, command: _Command, devices: Sequence[Device]) -> list[Device]:
        """Return the devices every word of the target fits, preferring ones that can do it."""
        words = _words(command.target)
        labels = self._labels
        if exact := [device for device in devices if words in labels[device.device_id]]:
            return exact
        fitting = [device for device in devices if self._fits(words, device)]
        able = [d for d in fitting if command.action in d.supported_actions] or fitting
        # "The lamp" fits every light, but means the only one that is called a lamp.
        named = [d for d in able if any(words <= label for label in labels[d.device_id])]
        return named if len(named) == 1 else able

    def _fits(self, words: frozenset[str], device: Device) -> bool:
        """Whether every word describes the device. "My room" does not mean the living room."""
        names_room = "room" not in words or self._rooms[device.room_id] <= words
        return names_room and words <= self._vocabulary[device.device_id]

    def _scene_in(self, message: str) -> str | None:
        """Return the scene a whole message asks for."""
        request = _SCENE_REQUEST.fullmatch(message)
        name = request[1] if request else message
        return self._scenes.get(name) or (
            self._scenes.get(re.sub(r" (?:scene|mode)$", "", name)) if request else None
        )

    def _explain_doors(self, message: str) -> Reply | None:
        """Opening a door is not unlocking it, so say what is possible instead."""
        match = _OPEN_OR_CLOSE.fullmatch(message)
        words = _words(match["asked"] or match["seen"]) if match else frozenset()
        if words and any(
            device.device_type is DeviceType.LOCK and words <= self._vocabulary[device.device_id]
            for device in self._devices
        ):
            return Reply("I can lock, unlock or check the lock, but not open or close the door.")
        return None


def _normalise(text: str) -> str:
    """Lower the case, straighten quotes and treat "bedroom-light" as "bedroom light"."""
    text = text.casefold().replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")
    # A new line starts a new request, so treat it like a comma between two of them.
    text = re.sub(r"\s*[\r\n]\s*", ", ", text.strip())
    return " ".join(re.sub(r"(?<=\w)-(?=[^\W\d])", " ", text).split())


def clean(message: str) -> str:
    """Return the command inside a message, without greetings, courtesies or final punctuation."""
    message = _normalise(message).rstrip(_ENDING)
    while match := _LEAD.match(message):
        message = message[match.end() :]
    while match := _TAIL.search(message):
        message = message[: match.start()].rstrip(_ENDING)
    return message


def _words(text: str) -> frozenset[str]:
    """Return the words that help to identify a device."""
    return frozenset(text.split()) - _FILLER


def _join_names(names: Sequence[str], word: str) -> str:
    """Return "A, B and C"."""
    *others, last = names or [""]
    return f"{', '.join(others)} {word} {last}" if others else last


def _parse(message: str) -> _Command | None:
    """Match a whole message to a command, without looking at what its target is."""
    for action, pattern in _COMMANDS:
        if match := pattern.fullmatch(message):
            found = match.groupdict()
            target, value = found.get("target") or "", None
            if number := found.get("number"):
                value = int(number)
            elif power := found.get("power"):
                value = power == "on"
            elif lock := found.get("lock"):
                value = lock == "lock"
            elif sensor := found.get("sensor") or found.get("temperature") and "temperature":
                target = f"{sensor} in {target}" if target else sensor
            return _Command(action, target, value)
    return None
