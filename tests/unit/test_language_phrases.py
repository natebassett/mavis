"""Typed commands are understood exactly, and anything doubtful never becomes an action."""

import random
import time

import pytest

from mavis.capabilities import Source
from mavis.home.fixtures import create_default_fixture
from mavis.home.models import Device, DeviceAction, DeviceType, Home, Room
from mavis.home.rules import DeviceCommand
from mavis.home.scenes import Scene
from mavis.language import ActionProposal, Clarification, PhraseProvider, Prompt, Reply

KITCHEN = "kitchen-main-light"
COFFEE = "kitchen-coffee-switch"
LAMP = "living-room-lamp"
SENSOR = "living-room-sensor"
BEDROOM = "bedroom-light"
DOOR = "entrance-door-lock"
WHICH_DEVICE = "Which device do you mean?"
HOW_BRIGHT = "How bright should the {} be, from 0 to 100?"
COURTEOUS = (
    "HI, hey HELLO ok okay Mavis please can you could you would you will you "
    "I want you to I’d like you to just now   switch on the coffee "
    "please thanks thank you now for me Mavis?!,"
)
MOVIE_COMMANDS = (
    "movie time|movie-time|apply movie time|start movie time scene|activate movie time mode|"
    "run movie time|set movie time|use movie time|do movie time|it’s movie time|"
    "turn on movie time|turn on movie time scene|turn on movie time mode"
).split("|")


@pytest.fixture
def provider() -> PhraseProvider:
    fixture = create_default_fixture()
    return PhraseProvider(fixture.home, iter(fixture.scenes))


@pytest.mark.parametrize(
    ("phrase", "action", "target", "settings"),
    [
        ("turn on the kitchen light", "set-power", KITCHEN, {"power": True}),
        ("switch off the coffee", "set-power", COFFEE, {"power": False}),
        ("put on that bedroom lamp", "set-power", BEDROOM, {"power": True}),
        ("turn my living room lamps off", "set-power", LAMP, {"power": False}),
        ("switch a plug on", "set-power", COFFEE, {"power": True}),
        ("put this one in the bedroom off", "set-power", BEDROOM, {"power": False}),
        ("turn kitchen main light on", "set-power", KITCHEN, {"power": True}),
        ("turn kitchen-main-light off", "set-power", KITCHEN, {"power": False}),
        ("turn on the sensor", "set-power", SENSOR, {"power": True}),
        ("turn on the living room", "set-power", LAMP, {"power": True}),
        ("turn the lamp on", "set-power", LAMP, {"power": True}),
        (COURTEOUS, "set-power", COFFEE, {"power": True}),
        ("set bedroom light brightness to 150%", "set-brightness", BEDROOM, {"brightness": 150}),
        ("dim the living room lamp at 35", "set-brightness", LAMP, {"brightness": 35}),
        ("dim the lamp at 9%", "set-brightness", LAMP, {"brightness": 9}),
        ("dim the living room to 20", "set-brightness", LAMP, {"brightness": 20}),
        ("set the living room to 20%", "set-brightness", LAMP, {"brightness": 20}),
        ("could you turn on the lamp?", "set-power", LAMP, {"power": True}),
        ("is the lamp on?", "read-state", LAMP, {}),
        ("brighten bedroom light to 100 percent", "set-brightness", BEDROOM, {"brightness": 100}),
        ("turn the bedroom light at 0", "set-brightness", BEDROOM, {"brightness": 0}),
        ("change the bedroom light to -2", "set-brightness", BEDROOM, {"brightness": -2}),
        ("dim the lamp in the living room +15 %", "set-brightness", LAMP, {"brightness": 15}),
        (
            "set brightness of plug to 999999999",
            "set-brightness",
            COFFEE,
            {"brightness": 999999999},
        ),
        ("turn up the bedroom light to 55", "set-brightness", BEDROOM, {"brightness": 55}),
        ("turn down the bedroom light to 9", "set-brightness", BEDROOM, {"brightness": 9}),
        ("lock the front door", "set-lock-state", DOOR, {"locked": True}),
        ("unlock the entrance", "set-lock-state", DOOR, {"locked": False}),
        ("is an entrance door unlocked?", "read-state", DOOR, {}),
        ("is the door locked?", "read-state", DOOR, {}),
        ("are the bedroom lamps on?", "read-state", BEDROOM, {}),
        ("is the coffee off?", "read-state", COFFEE, {}),
        ("is there motion?", "read-state", SENSOR, {}),
        ("is there any motion in the living room?", "read-state", SENSOR, {}),
        ("what is the temperature?", "read-state", SENSOR, {}),
        ("what’s the temperature in the living room?", "read-state", SENSOR, {}),
        ("how warm is it?", "read-state", SENSOR, {}),
        ("how hot is it in the living room?", "read-state", SENSOR, {}),
        ("how cold is it in here?", "read-state", SENSOR, {}),
        ("any motion?", "read-state", SENSOR, {}),
        ("what is the state of the kitchen light?", "read-state", KITCHEN, {}),
        ("what's the status of the plug?", "read-state", COFFEE, {}),
        ("what's the brightness of the bedroom light?", "read-state", BEDROOM, {}),
        ("check the lock", "read-state", DOOR, {}),
        ("how bright is the bedroom lamp?", "read-state", BEDROOM, {}),
        ("status of the coffee", "read-state", COFFEE, {}),
        *((phrase, "apply-scene", "movie-time", {}) for phrase in MOVIE_COMMANDS),
        ("bedtime", "apply-scene", "bedtime", {}),
    ],
)
def test_commands(
    provider: PhraseProvider, phrase: str, action: str, target: str, settings: dict[str, bool | int]
) -> None:
    key = "scene_id" if action == "apply-scene" else "device_id"
    assert provider.respond(Prompt(phrase)) == ActionProposal(
        "home", action, {key: target, **settings}, Source.PHRASE
    )


@pytest.mark.parametrize(
    ("phrase", "question"),
    [
        (
            "turn on the lights",
            "Which one do you mean: Kitchen Main Light, Living Room Lamp or Bedroom Light?",
        ),
        ("check kitchen", "Which one do you mean: Kitchen Main Light or Kitchen Coffee Switch?"),
        ("dim the lamp", HOW_BRIGHT.format("Living Room Lamp")),
        ("turn up the bedroom light", HOW_BRIGHT.format("Bedroom Light")),
        ("turn the bedroom light down", HOW_BRIGHT.format("Bedroom Light")),
        *(
            (phrase, WHICH_DEVICE)
            for phrase in ("turn on", "turn it off", "switch them on", "lock that")
        ),
    ],
)
def test_clarifications(provider: PhraseProvider, phrase: str, question: str) -> None:
    assert provider.respond(Prompt(phrase)) == Clarification(question)


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        (phrase, expected)
        for phrases, expected in [
            ("open the door|close the front door|is the door open?", "not open or close the door"),
            (
                "apply reading scene|turn on missing scene",
                "do not know that scene|movie time|bedtime",
            ),
            (
                "turn on unicorn lamp|dim mystery lamp|check living sensor gizmo|"
                "turn on the lamp because I asked|turn on the lamp and something else|"
                "dim the lamp 1234567890|brighten the lamp to 1e2|turn on the \0lamp|"
                "unlock the garage door|unlock the door is a bad idea|unlock the door or lock it|"
                "turn on the lamp off|is there motion in the kitchen|turn off the light in my room|"
                "turn down the living room to 18",
                "cannot find|kitchen main light|entrance door lock",
            ),
            (
                "turn on all lights|dim every light to 20|switch both lamps off|"
                "turn everything off|lock each door|are all the lights off",
                "one device at a time|movie time|bedtime",
            ),
            (
                "turn on the lamp and lock the door|turn on the lamp, then lock the door|"
                "unlock the door\nlock the door|unlock the door\r\nturn on the lamp|"
                "bedtime and movie time|check the lamp, lock the door",
                "one thing at a time",
            ),
            ("bedtime?|movie time?|lock the door?|dim the lamp to 5?", "was that a question"),
            (
                "don't turn on the lamp|do not lock the door|never unlock the door|"
                "dont start bedtime|no need to switch it on|don’t start movie time",
                "nothing was changed",
            ),
            (
                "turn on the lamp if I ask|when I arrive turn on the lamp|"
                "unlock the door whenever I arrive|lock the door unless I leave|"
                "leave it until you can turn it on|after bedtime lock the door|"
                "before bedtime lock the door|turn on the lamp later|bedtime tonight|"
                "movie time tomorrow|every Monday use bedtime|turn on the lamp next time|"
                "turn on the lamp at 9|dim the lamp at 9pm|dim the lamp at 9:30|dim lamp at 35 pm|"
                "dim the lamp at 9|dim the lamp in 10|dim the lamp for 10|dim the lamp at 24|"
                "turn on the lamp in 10 minutes|lock the door for 5 minutes|"
                "turn on the lamp in half an hour|unlock the door 5 minutes from now|"
                "turn on the lamp every morning|turn on the lamp soon|lock the door at noon|"
                "bedtime Monday|bedtime Tuesday|bedtime Wednesday|bedtime Thursday|"
                "bedtime Friday|bedtime Saturday|bedtime Sunday",
                "only act right now",
            ),
        ]
        for phrase in phrases.split("|")
    ],
)
def test_replies(provider: PhraseProvider, phrase: str, expected: str) -> None:
    result = provider.respond(Prompt(phrase))
    assert isinstance(result, Reply)
    assert all(part in result.text.casefold() for part in expected.split("|"))


@pytest.mark.parametrize(
    "phrase",
    (
        "should I turn on the lamp|did you lock the door|why did you turn on the lamp|"
        "how do I unlock the door|who unlocked the door|I turned on the lamp|"
        'she said unlock the door|"turn on the lamp"|‘unlock the door’|'
        "please tell me to switch off the lamp|the lamp is on|what's the capital of France?|"
        "when is lunch||yes|\0|set the lamp to 10.5|could you not unlock the door|"
        "yes unlock the door|cancel the unlock|make coffee|good night|bedtime story|is it bedtime|"
        "what do you do when it rains|status|hello|open the window|when is movie time|"
        "set the living room to 20|set bedtime to 9"
    ).split("|"),
)
def test_unrecognised(provider: PhraseProvider, phrase: str) -> None:
    assert provider.respond(Prompt(phrase)) is None


@pytest.mark.parametrize(
    ("earlier", "answer", "action", "device", "settings"),
    [
        (("turn on the light",), "the kitchen one", "set-power", KITCHEN, {"power": True}),
        (("dim the lamp",), "35", "set-brightness", LAMP, {"brightness": 35}),
        (("dim the lamp",), "35%", "set-brightness", LAMP, {"brightness": 35}),
        (("turn it off",), "the bedroom light", "set-power", BEDROOM, {"power": False}),
        (("dim the light", "living room"), "35%", "set-brightness", LAMP, {"brightness": 35}),
        (
            ("turn on the light", "the kitchen"),
            "kitchen light",
            "set-power",
            KITCHEN,
            {"power": True},
        ),
        (("turn off the lights",), "unlock the door", "set-lock-state", DOOR, {"locked": False}),
    ],
)
def test_follow_up(
    provider: PhraseProvider,
    earlier: tuple[str, ...],
    answer: str,
    action: str,
    device: str,
    settings: dict[str, bool | int],
) -> None:
    assert provider.respond(Prompt(answer, earlier=earlier)) == ActionProposal(
        "home", action, {"device_id": device, **settings}, Source.PHRASE
    )


@pytest.mark.parametrize(
    ("earlier", "answer", "kind"),
    [
        (("dim the lamp",), "the living room one", Clarification),
        (("turn on the light",), "the coffee plug", type(None)),
        (("turn it off",), "the bedroom light for tomorrow", type(None)),
        (("turn it off",), "not the bedroom light", type(None)),
        (("turn on the light",), "both", type(None)),
        (("turn on the light",), "the bathroom one", type(None)),
        (("turn on the light",), "lock the", Clarification),
        (("turn on the light and lock the door",), "kitchen", type(None)),
        (("don't dim the lamp",), "35", type(None)),
        # The second choice, not 2%.
        (("dim the light",), "2", type(None)),
        (("tell me a joke",), "kitchen", type(None)),
    ],
)
def test_incomplete_follow_up(
    provider: PhraseProvider, earlier: tuple[str, ...], answer: str, kind: type
) -> None:
    assert isinstance(provider.respond(Prompt(answer, earlier=earlier)), kind)


def test_configured_vocabulary() -> None:
    room = Room("studio", "Writing Studio")
    power = DeviceAction.SET_POWER
    device = Device("task-fixture", "Drafting Sconce", DeviceType.LIGHT, room.room_id, {power})
    command = DeviceCommand(device.device_id, power, {"power": True})
    scene = Scene("work-session", "Focus Session", (command,))
    provider = PhraseProvider(Home("annex", "Annex", (room,), devices=(device,)), (scene,))
    turn_on = {"device_id": device.device_id, "power": True}
    proposal = ActionProposal("home", "set-power", turn_on, Source.PHRASE)
    for target in ("task fixture", "Drafting Sconce", "the lamp in the writing studio"):
        assert provider.respond(Prompt(f"turn on {target}")) == proposal
    proposal = ActionProposal("home", "apply-scene", {"scene_id": scene.scene_id}, Source.PHRASE)
    assert all(provider.respond(Prompt(s)) == proposal for s in ("Focus Session", "work-session"))
    assert isinstance(provider.respond(Prompt("turn on the bedroom light")), Reply)
    assert provider.respond(Prompt("bedtime")) is None


@pytest.mark.parametrize(
    "message",
    ["turn on " + "the " * 20_000, "hi " * 20_000, "lamp and " * 20_000, "x" * 100_000],
    ids=["fillers", "greetings", "joins", "one word"],
)
def test_a_very_long_message_is_answered_quickly(provider: PhraseProvider, message: str) -> None:
    started = time.perf_counter()
    assert not isinstance(provider.respond(Prompt(message)), ActionProposal)
    assert time.perf_counter() - started < 2


def test_shuffled_phrases(provider: PhraseProvider) -> None:
    rng = random.Random(0)
    unsafe = (
        "don't|do not|never|dont|no need to|if|when|whenever|unless|until|after|before|later|"
        "tonight|tomorrow|every|next time|at 9pm|at ten|at half past nine|"
        "in 10 minutes|for 5 minutes|monday"
    ).split("|")
    words = (
        "turn dim unlock switch please the on off bedtime door light lamp bedroom kitchen now to "
        "35 and lock"
    ).split()
    for _ in range(3000):
        sample = rng.choices(words + unsafe, k=rng.randint(1, 9))
        rng.shuffle(sample)
        phrase = " ".join(sample)
        result = provider.respond(Prompt(phrase))
        if any(word in unsafe for word in sample):
            assert not isinstance(result, ActionProposal) or result.action == "read-state", phrase


@pytest.mark.parametrize(
    ("message", "earlier", "it", "brightness"),
    [
        ("dim the lamp", (), "", 30),
        ("dim the bedroom light", (), "", 30),
        ("dim it", (), LAMP, 30),
        ("dim the lamp to 60", (), "", 60),
        ("living room lamp", ("dim",), "", 30),
        ("living room lamp", ("dim the light",), "", 30),
    ],
)
def test_dim_without_a_number_uses_the_usual_level(
    provider: PhraseProvider, message: str, earlier: tuple[str, ...], it: str, brightness: int
) -> None:
    result = provider.respond(Prompt(message, earlier, it=it, dim_to=30))

    assert isinstance(result, ActionProposal)
    assert (result.parameters["brightness"], result.source) == (brightness, Source.PHRASE)


@pytest.mark.parametrize("message", ["brighten the lamp", "turn up the lamp", "turn the lamp down"])
def test_only_dim_uses_the_usual_level(provider: PhraseProvider, message: str) -> None:
    result = provider.respond(Prompt(message, dim_to=30))

    assert result == Clarification(HOW_BRIGHT.format("Living Room Lamp"))


def test_a_question_about_dimming_does_not_dim(provider: PhraseProvider) -> None:
    assert isinstance(provider.respond(Prompt("dim the lamp?", dim_to=30)), Reply)


@pytest.mark.parametrize("message", ["kitchen", "the one in the bedroom", "lamp 2", "20", ""])
def test_devices_rooms_and_numbers_alone_could_answer_a_question(provider, message):
    assert provider.is_answer(message)


@pytest.mark.parametrize("message", ["kitchen party", "film night", "turn on the lamp"])
def test_other_messages_could_not(provider, message):
    assert not provider.is_answer(message)
