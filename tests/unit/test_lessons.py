"""A lesson is read in exactly one way, or not at all."""

import pytest

from mavis.conversation.lessons import HOW_TO_TEACH, LessonReader, UnclearLessonError, is_phrase
from mavis.home import DeviceCommand, create_default_fixture
from mavis.language import PhraseProvider

LAMP_ON = DeviceCommand("living-room-lamp", "set-power", {"power": True})
LAMP_20 = DeviceCommand("living-room-lamp", "set-brightness", {"brightness": 20})
KITCHEN_OFF = DeviceCommand("kitchen-main-light", "set-power", {"power": False})


@pytest.fixture(scope="module")
def reader():
    fixture = create_default_fixture()
    return LessonReader(PhraseProvider(fixture.home, fixture.scenes))


@pytest.mark.parametrize(
    "lesson",
    [
        "film night, dim the lamp to 20 and turn off the kitchen light",
        "film night dim the lamp to 20 then turn off the kitchen light",
        "film night then dim the lamp to 20, turn off the kitchen light",
        "film night, i want you to dim the lamp to 20, and then turn off the kitchen light",
        '"film night", dim the lamp to 20 and turn off the kitchen light',
        "\N{LEFT DOUBLE QUOTATION MARK}film night,\N{RIGHT DOUBLE QUOTATION MARK} "
        "dim the lamp to 20 and turn off the kitchen light",
        "'film night' dim the lamp to 20 and turn off the kitchen light",
    ],
)
def test_the_phrase_and_steps_are_found(reader, lesson):
    assert reader.read(lesson) == ("film night", (LAMP_20, KITCHEN_OFF))


def test_it_means_the_device_of_the_step_before(reader):
    assert reader.read("party, turn on the lamp and dim it to 20")[1] == (LAMP_ON, LAMP_20)


def test_quotes_settle_where_the_phrase_ends(reader):
    lesson = "party just turn on the lamp"
    with pytest.raises(UnclearLessonError, match="where the phrase ends"):
        reader.read(lesson)

    assert reader.read('"party just" turn on the lamp') == ("party just", (LAMP_ON,))


@pytest.mark.parametrize(
    ("lesson", "reason"),
    [
        ("goodnight", HOW_TO_TEACH),
        ("goodnight make it cosy", HOW_TO_TEACH),
        ("goodnight, make it cosy", 'I do not understand "make it cosy".'),
        ("goodnight, turn on the lamp and the kitchen light", 'understand "the kitchen light"'),
        ("goodnight, turn it on", "Which device do you mean?"),
        ("goodnight, dim the lamp", "How bright should the Living Room Lamp be"),
        ("goodnight, turn on the light", "Which one do you mean"),
        ("goodnight, turn on the heater", 'I cannot find "the heater"'),
        ("goodnight, turn on the lamp at 9pm", "not later or on a condition"),
        ("goodnight, turn on the lamp if it is dark", "not later or on a condition"),
        ("goodnight, movie time", "A routine cannot start another one."),
        ("goodnight, is the lamp on", "does not change anything"),
        ("one two three four five six seven, turn on the lamp", "one to six words"),
        ("50% off, turn on the lamp", "only letters, numbers and apostrophes"),
        ("film night dim the lamp, turn off the kitchen light", "Please put it in quotes."),
    ],
)
def test_an_unclear_lesson_is_refused_with_a_reason(reader, lesson, reason):
    with pytest.raises(UnclearLessonError) as refused:
        reader.read(lesson)

    assert reason in str(refused.value)


@pytest.mark.parametrize(
    "phrase",
    ["party", "tea at mum's", "level 42", "un caf\xe9", "a b c d e f"],
)
def test_what_can_be_a_phrase(phrase):
    assert is_phrase(phrase)


@pytest.mark.parametrize("phrase", ["", "'", "a b c d e f g", "x" * 61, "a_b", "tea!", "tea and"])
def test_what_cannot_be_a_phrase(phrase):
    assert not is_phrase(phrase)
