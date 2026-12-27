"""Fixed phrases take priority and model proposals are checked before use."""

from dataclasses import replace

import pytest

from mavis.capabilities import Source
from mavis.home import create_default_fixture
from mavis.language import (
    ActionProposal,
    Clarification,
    InvalidModelOutputError,
    LayeredProvider,
    ModelUnavailableError,
    PhraseProvider,
    Prompt,
    Reply,
    ScriptedProvider,
)
from mavis.language.honesty import NOTHING_CHANGED

TURN_ON = ActionProposal("home", "set-power", {"device_id": "bedroom-light", "power": True})
READ = ActionProposal("home", "read-state", {"device_id": "bedroom-light"})
INDIRECT = "I can barely see in here."


@pytest.fixture
def phrases():
    home = create_default_fixture()
    return PhraseProvider(home.home, home.scenes)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Turn on the bedroom light", replace(TURN_ON, source=Source.PHRASE)),
        ("Turn on", Clarification("Which device do you mean?")),
        ("Don't turn on the bedroom light", Reply("Nothing was changed.")),
    ],
    ids=["action", "clarification", "reply"],
)
def test_phrases_answer_without_the_model(phrases, message, expected):
    model = ScriptedProvider([])

    assert LayeredProvider(phrases, model).respond(Prompt(message)) == expected
    assert model.prompts == []


@pytest.mark.parametrize("message", ["help", "hello", "good morning", "goodbye", "what can you do"])
def test_builtin_replies_skip_the_model(phrases, message):
    model = ScriptedProvider([])

    assert LayeredProvider(phrases, model).respond(Prompt(message)) is None
    assert model.prompts == []


@pytest.mark.parametrize("message", [INDIRECT, "Help me choose something to watch."])
def test_model_gets_the_original_prompt(phrases, message):
    prompt = Prompt(message, ("I am in my room.",), ("I like animation.",), "Where are you?")
    model = ScriptedProvider([TURN_ON])

    assert LayeredProvider(phrases, model).respond(prompt) is TURN_ON
    assert len(model.prompts) == 1
    assert model.prompts[0] is prompt


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("I don't want the lamp on.", "Nothing was changed."),
        (
            "I need the lamp on later.",
            "I can only act right now, not later or on a condition. Nothing was changed.",
        ),
        (
            "Do I need the lamp on?",
            "Was that a question? To make it happen, leave out the question mark.",
        ),
        (
            "My neighbour asked for the lamp on.",
            "Is that what you want too? If so, just ask me for it. Nothing was changed.",
        ),
    ],
    ids=["negation", "later", "question", "someone-else"],
)
def test_a_message_can_block_a_model_change(phrases, message, expected):
    prompt, model = Prompt(message), ScriptedProvider([TURN_ON])

    assert LayeredProvider(phrases, model).respond(prompt) == Reply(expected)
    assert model.prompts == [prompt]


@pytest.mark.parametrize(
    "message",
    [
        "I'd rather you didn't put the bedroom light on",
        "you shouldn't put the bedroom light on",
        "leave the bedroom light off please",
        "in five minutes I'd like the bedroom light on",
        "the bedroom light would be nice once the film's finished",
        "I want the bedroom light at half nine",
        "have the bedroom light on by 9",
        "should I have the bedroom light on",
        "how do I get the bedroom light on",
        "would you recommend having the bedroom light on?",
        "mum texted: put the bedroom light on",
        "my flatmate reckons the bedroom light should be on",
    ],
)
def test_ordinary_ways_of_not_asking_change_nothing(phrases, message):
    model = ScriptedProvider([TURN_ON])

    assert isinstance(LayeredProvider(phrases, model).respond(Prompt(message)), Reply)


@pytest.mark.parametrize(
    "message",
    [
        "I can't see what I'm doing in the bedroom",
        "bedroom light as bright as it goes",
        "I already told you, get the bedroom light on",
        "how about some light in the bedroom",
        "pop the bedroom light on if you don't mind",
        "could you get the bedroom light?",
    ],
)
def test_ordinary_ways_of_asking_still_work(phrases, message):
    model = ScriptedProvider([TURN_ON])

    assert LayeredProvider(phrases, model).respond(Prompt(message)) is TURN_ON


@pytest.mark.parametrize("answer", ["nah", "not now", "actually no", "no it's fine", "no"])
def test_declining_an_offer_changes_nothing(phrases, answer):
    prompt = Prompt(answer, ("it's dark in here",), question="Shall I turn on the bedroom light?")
    model = ScriptedProvider([TURN_ON])

    assert LayeredProvider(phrases, model).respond(prompt) == Reply("OK, nothing was changed.")


@pytest.mark.parametrize("answer", ["ok", "yes please", "go ahead", "sure", "no, the bedroom one"])
def test_an_offer_can_be_accepted_or_corrected(phrases, answer):
    prompt = Prompt(answer, ("it's dark in here",), question="Shall I turn on a light?")

    assert LayeredProvider(phrases, ScriptedProvider([TURN_ON])).respond(prompt) is TURN_ON


@pytest.mark.parametrize("earlier", ["I don't want the lamp on.", "I need the lamp on later."])
def test_an_earlier_message_can_block_a_model_change(phrases, earlier):
    model = ScriptedProvider([TURN_ON])

    assert isinstance(
        LayeredProvider(phrases, model).respond(Prompt("the bedroom one", (earlier,))), Reply
    )


@pytest.mark.parametrize("earlier", ["Do I need the lamp on?", "I don't like the dark"])
def test_a_plain_yes_settles_what_was_said_before(phrases, earlier):
    prompt = Prompt("yes", (earlier,), question="Shall I turn it on?")

    assert LayeredProvider(phrases, ScriptedProvider([TURN_ON])).respond(prompt) is TURN_ON


@pytest.mark.parametrize(
    "prompt",
    [
        Prompt("Do I need the lamp on?"),
        Prompt(INDIRECT, earlier=("I don't want the lamp on.",)),
    ],
    ids=["current-question", "earlier-negation"],
)
def test_model_can_still_read_a_device(phrases, prompt):
    model = ScriptedProvider([READ])

    assert LayeredProvider(phrases, model).respond(prompt) is READ
    assert model.prompts == [prompt]


@pytest.mark.parametrize(
    "output",
    [Reply("That sounds gloomy."), Clarification("Which room?")],
    ids=["reply", "question"],
)
def test_model_words_pass_through(phrases, output):
    model = ScriptedProvider([output])

    assert LayeredProvider(phrases, model).respond(Prompt(INDIRECT)) is output


def test_a_reply_cannot_claim_what_did_not_happen(phrases):
    model = ScriptedProvider([Reply("I've turned it on.")])

    assert LayeredProvider(phrases, model).respond(Prompt(INDIRECT)) == Reply(NOTHING_CHANGED)


@pytest.mark.parametrize("output", [TURN_ON, Clarification("The bedroom light?")])
def test_the_model_may_find_a_device_the_phrases_cannot(phrases, output):
    model = ScriptedProvider([output])

    assert LayeredProvider(phrases, model).respond(Prompt("turn on the reading light")) is output


@pytest.mark.parametrize(
    "line", [Reply("No idea."), ModelUnavailableError("down"), ConnectionRefusedError()]
)
def test_an_unknown_device_is_named_when_the_model_cannot_help(phrases, line):
    answer = LayeredProvider(phrases, ScriptedProvider([line])).respond(
        Prompt("turn on the garage light")
    )

    assert answer.text.startswith('I cannot find "the garage light". The devices are:')


@pytest.mark.parametrize("error_type", [ModelUnavailableError, InvalidModelOutputError, KeyError])
def test_model_errors_are_raised_unchanged(phrases, error_type):
    error = error_type("model failed")
    model = ScriptedProvider([error])

    with pytest.raises(error_type) as raised:
        LayeredProvider(phrases, model).respond(Prompt(INDIRECT))

    assert raised.value is error


@pytest.mark.parametrize(
    ("problem", "expected"),
    [(None, None), ("model stopped", "model stopped, so I only know the built-in phrases")],
    ids=["healthy", "unavailable"],
)
def test_problem_reports_the_model_problem(phrases, monkeypatch, problem, expected):
    model = ScriptedProvider([])
    monkeypatch.setattr(model, "problem", lambda: problem)

    assert LayeredProvider(phrases, model).problem() == expected


def test_name_lists_both_providers(phrases):
    assert LayeredProvider(phrases, ScriptedProvider([])).name == "built-in phrases, then script"
