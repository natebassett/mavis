"""Understands typed home commands by fixed rules, so Mavis is useful without a model.

The whole message must be a command. One that only contains a command, such as "she said unlock
the door" or "unlock the door at nine", never leads to a change.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from mavis.capabilities import Source
from mavis.home import Device, DeviceType, Home, Scene
from mavis.language.contracts import ActionProposal, Clarification, Output, Prompt, Reply

NOT_LATER = "I can only act right now, not later or on a condition. Nothing was changed."

_LEAD = re.compile(
    r"(?:hi|hey|hello|ok|okay|mavis|please|(?:can|could|would|will) you|"
    r"i want you to|i'd like you to|just|now)(?:[ ,]+|$)"
)
_TAIL = re.compile(r"(?:^|[ ,]+)(?:please|thanks|thank you|now|for me|mavis)$")
ONLY_ASKED = "Was that a question? To make it happen, leave out the question mark."
_ENDING = " ,.;:!?…"
_FILLER = frozenset("the my a an that this one in of here it them".split())
_WORDS_FOR_TYPE = {
    DeviceType.LIGHT: "light lights lamp lamps",
    DeviceType.SWITCH: "switch plug",
    DeviceType.LOCK: "lock door front",
    DeviceType.SENSOR: "sensor temperature motion",
}

_NEGATION = re.compile(
    r"\b(?:don't(?! mind)|dont(?! mind)|do not|didn't|shouldn't|mustn't|wouldn't|never|"
    r"no need to|rather not|stop \w+ing)\b"
)
_LEAVE = re.compile(r"\bleave\b.*\b(?:on|off|alone|locked|unlocked|it|them)\b")
_NUMBER_WORD = (
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|"
    r"forty|forty five|fifty)"
)
_UNIT = r"(?:second|minute|hour|day|week|month|sec|min|hr)s?"
_TIME = re.compile(
    # "Check if the door is locked" is not a condition.
    r"\b(?:(?<!check )(?<!see )(?<!know )if(?! you don'?t mind)|"
    r"when|whenever|once|unless|until|till|after|before|later|soon|"
    r"tonight|tomorrow|noon|sunset|sunrise|dusk|dawn|in a (?:bit|while|moment)|"
    r"midnight|next time|every (?:\w+day|day|night|morning|afternoon|evening|week|hour)|"
    rf"in the (?:morning|afternoon|evening)|(?:in|for) (?:\d+|{_NUMBER_WORD})$|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|"
    rf"(?:\d+|{_NUMBER_WORD}|an?|half an|a few|a couple of) {_UNIT}|"
    r"\d+(?::\d+)? *(?:am|pm)|at \d+:\d+)\b|"
    # "At 9" is a time, but "at 9%" and "at 35" are a brightness.
    r"\bat [+-]?(?:[1-9]|1\d|2[0-4])(?!\d| *%| percent)|"
    r"\bby (?:[1-9]|1[0-2])(?!\d| *%| percent)|"
    rf"\bat (?:about |around )?(?:half (?:past|\d|{_NUMBER_WORD})|(?:a )?quarter (?:past|to)|"
    rf"{_NUMBER_WORD})\b(?! per ?cent)"
)
# "I already said" is the person insisting, so it is not something they heard from someone else.
_INSISTS = re.compile(r"\bi (?:\w+ )?(?:said|told|asked)\b")
_REPORTED = re.compile(
    r"\b(?:said|says|saying|told|tells|asked|asks|texted|messaged|shouted|wrote|reckons|thinks)\b"
)
_SEVERAL = re.compile(r"\b(?:all|every|both|everything|each)\b")
_JOIN = re.compile(r",? (?:and then|and|then) |, ")
# Words that show a message is about the home even when it is not a command Mavis can follow.
_HOME_VERB = re.compile(
    r"\b(?:turn|switch|dim|brighten|lock|unlock)\b|^(?:set|put|change|start|apply|activate)\b"
)
_QUESTION = re.compile(r"(?:what|when|who|why|how|is|are|do|did|does|should)\b")
_ADVICE = r"(?:recommend|suggest|advise|say|think|tell|explain)"
_POLITE_REQUEST = re.compile(rf"\b(?:can|could|will|would) you\b(?! {_ADVICE}\b)", re.IGNORECASE)
# How people begin a question, even without a question mark. "How about some light?" is a request.
_ASKS = re.compile(
    r"(?:what|when|where|who|why|how|is|are|did|does|should|do (?:i|you|we|they))\b(?! about\b)|"
    rf"(?:can|could|will|would) you {_ADVICE}\b"
)
_AGREES = re.compile(r"(?:(?:ok|okay|yes|y|yeah|yep|sure|please|go ahead|go on|do it)\b[ ,.!]*)+")
# "No, the bedroom one" is a correction, not a refusal.
_DECLINES = re.compile(r"(?:actually |oh )?(?:no|nah|nope|not)\b(?!.*\b(?:one|instead|other)\b)")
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
        ("set-brightness", rf"(?:(?P<dim>dim)|brighten|turn (?:up|down))(?: {_X})?"),
        ("set-brightness", rf"turn {_X} (?:up|down)"),
        ("set-power", rf"(?:turn|switch|put) (?P<power>on|off)(?: {_X})?"),
        ("set-power", rf"(?:turn|switch|put) {_X} (?P<power>on|off)"),
        ("set-lock-state", rf"(?P<lock>lock|unlock)(?: {_X})?"),
        ("read-state", rf"(?:is|are) {_X} (?:on|off|locked|unlocked)"),
        ("read-state", rf"(?:check|see) (?:if|whether) {_X} (?:is|are) (?:on|off|locked|unlocked)"),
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


class UnknownDevice(Reply):
    """The reply to a clear command for something these rules cannot match to a device."""

    __slots__ = ()


@dataclass(frozen=True, slots=True)
class _Command:
    """A recognised command before its target has been matched to a device."""

    action: str
    target: str
    value: bool | int | None = None
    # Said "dim" without a number, so a usual dim level may stand in for one.
    is_bare_dim: bool = False

    def propose(self, device: Device) -> ActionProposal:
        parameters: dict[str, str | bool | int] = {"device_id": device.device_id}
        if self.value is not None:
            field = {"set-power": "power", "set-brightness": "brightness"}.get(
                self.action, "locked"
            )
            parameters[field] = self.value
        return ActionProposal("home", self.action, parameters, Source.PHRASE)


class PhraseProvider:
    """Answers typed commands about the devices and scenes of one home."""

    name = "built-in phrases"

    def __init__(self, home: Home, scenes: Iterable[Scene]) -> None:
        self._rooms = {room.room_id: _words(_normalise(room.name)) for room in home.rooms}
        self._devices = home.devices
        self._names = {device.device_id: _normalise(device.name) for device in home.devices}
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
        self._home_words = frozenset().union(*self._vocabulary.values())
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
        alone = self._understand(message, prompt)
        changes = isinstance(alone, ActionProposal) and alone.action != "read-state"
        if changes and "?" in prompt.message and (question := _only_asks(prompt.message)):
            return question
        if isinstance(alone, ActionProposal) or not prompt.earlier:
            return alone
        # Start from the first question, and drop the oldest messages if they do not lead here.
        earlier = [clean(text) for text in prompt.earlier]
        attempts = (
            self._complete(earlier[start:], message, prompt) for start in range(len(earlier))
        )
        return next(filter(None, attempts), alone)

    def problem(self) -> None:
        """Fixed phrases always work."""

    def is_answer(self, message: str) -> bool:
        """Whether a message is only devices, rooms and numbers, so it could answer a question."""
        return all(word in self._home_words or word.isdigit() for word in _words(message))

    def _understand(self, message: str, prompt: Prompt) -> Output | None:
        """Answer one message, checking every reason not to act before proposing anything."""
        command, scene_id = self._command_in(message, prompt.it), self._scene_in(message)
        mentions_scene = not _QUESTION.match(message) and any(
            re.search(rf"\b{re.escape(label)}\b", message) for label in self._scenes
        )
        if not (command or scene_id or mentions_scene or _HOME_VERB.search(message)):
            return self._explain_doors(message)

        if reason := _refused_or_later(message):
            return reason
        parts = split_commands(message)
        if sum(_parse(part) is not None or part in self._scenes for part in parts) > 1:
            return Reply("One thing at a time, please. Nothing was changed.")
        if (command or scene_id) and _SEVERAL.search(message):
            return Reply(
                "I can only do one device at a time for now. "
                f"These scenes change several: {self._scene_names}."
            )
        if scene_id:
            return ActionProposal("home", "apply-scene", {"scene_id": scene_id}, Source.PHRASE)
        if _SCENE_REQUEST.fullmatch(message) and re.search(r"\bscene\b", message):
            return Reply(f"I do not know that scene. The scenes are: {self._scene_names}.")
        return self._resolve(command, self._devices, prompt.dim_to) if command else None

    def _command_in(self, message: str, it: str) -> _Command | None:
        """Return the command a whole message gives, with "it" replaced by the device it means."""
        command = _parse(message)
        if command and command.target == "it" and it in self._names:
            return replace(command, target=self._names[it])
        return command

    def _complete(self, earlier: Sequence[str], message: str, prompt: Prompt) -> Output | None:
        """Fill in an unclear command from short answers, or return None if they do not fit.

        An answer may only name a device or give a number, so it can never change the command.
        """
        original, *answers = earlier
        command, devices = self._command_in(original, prompt.it), self._devices
        if command is None or not isinstance(self._understand(original, prompt), Clarification):
            return None
        for answer in (*answers, message):
            number = re.fullmatch(_NUMBER, answer)
            if number and command.action == "set-brightness" and command.value is None:
                # "2" may mean the second choice, so it is a brightness only for a known device.
                if not _words(command.target) or len(self._matches(command, devices)) != 1:
                    return None
                command = replace(command, value=int(number["number"]), is_bare_dim=False)
                continue
            words = _words(answer)
            if not words or not words <= self._home_words or _parse(answer):
                return None
            if _words(command.target):
                devices = self._matches(command, devices)
            command = replace(command, target=answer)
        outcome = self._resolve(command, devices, prompt.dim_to)
        return None if isinstance(outcome, Reply) else outcome

    def _resolve(self, command: _Command, devices: Sequence[Device], dim_to: int | None) -> Output:
        """Turn a command into a proposal, or ask for whatever is missing."""
        if not _words(command.target):
            return Clarification("Which device do you mean?")
        matches = self._matches(command, devices)
        if not matches:
            names = _join_names([device.name for device in self._devices], "and") or "none"
            return UnknownDevice(f'I cannot find "{command.target}". The devices are: {names}.')
        if len(matches) > 1:
            names = _join_names([device.name for device in matches], "or")
            return Clarification(f"Which one do you mean: {names}?")
        device = matches[0]
        if command.is_bare_dim:
            command = replace(command, value=dim_to)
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


def split_commands(message: str) -> list[str]:
    """Return the parts of a message that "and", "then" or a comma separates."""
    return _JOIN.split(message)


def agrees(text: str) -> bool:
    """Whether a whole message only agrees, such as "ok" or "yes, go ahead"."""
    return _AGREES.fullmatch(_normalise(text)) is not None


def reason_not_to_act(prompt: Prompt) -> Reply | None:
    """Return what to say if a change that a model suggests must not happen.

    That is when a message says not to or means later, or when the last one declines an offer,
    repeats somebody else or only asks a question.
    """
    message = clean(prompt.message)
    if prompt.question and agrees(prompt.message):
        # A plain yes to a question that was just asked settles whatever was said before it.
        return None
    if prompt.question and _DECLINES.match(message):
        return Reply("OK, nothing was changed.")
    for text in (*map(clean, prompt.earlier), message):
        if reason := _refused_or_later(text):
            return reason
    if _REPORTED.search(_INSISTS.sub("", message)):
        return Reply("Is that what you want too? If so, just ask me for it. Nothing was changed.")
    return _only_asks(prompt.message)


def is_question(text: str) -> bool:
    """Whether a message has a question mark and is not a request such as "can you...?"."""
    return "?" in text and not _POLITE_REQUEST.search(text)


def _only_asks(text: str) -> Reply | None:
    return Reply(ONLY_ASKED) if is_question(text) or _ASKS.match(clean(text)) else None


def _refused_or_later(message: str) -> Reply | None:
    if _NEGATION.search(message):
        return Reply("Nothing was changed.")
    if _TIME.search(message):
        return Reply(NOT_LATER)
    return Reply("Nothing was changed.") if _LEAVE.search(message) else None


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
            return _Command(action, target, value, is_bare_dim=bool(found.get("dim")))
    return None
