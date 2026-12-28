"""The language model contract: only valid, timely answers get through."""

import threading

import pytest

from mavis.language import (
    ActionProposal,
    Clarification,
    InvalidModelOutputError,
    ModelUnavailableError,
    Prompt,
    Reply,
    ScriptedProvider,
    consult,
    parse_output,
)

HELLO = Prompt("hello")


@pytest.mark.parametrize(
    ("raw", "output"),
    [
        ('{"type": "reply", "text": " Hello "}', Reply("Hello")),
        ({"type": "clarification", "question": "Which one?"}, Clarification("Which one?")),
        (
            '{"type": "action", "capability": "Home", "action": "set-power",'
            ' "parameters": {"device_id": "bedroom-light", "power": true}}',
            ActionProposal("home", "set-power", {"device_id": "bedroom-light", "power": True}),
        ),
    ],
)
def test_the_three_kinds_of_answer_are_told_apart(raw, output):
    assert parse_output(raw) == output
    assert consult(ScriptedProvider([raw]), HELLO, 5) == output


@pytest.mark.parametrize(
    "raw",
    [
        "Sure, I have unlocked the door!",
        "",
        "[]",
        "null",
        '{"text": "no type"}',
        '{"type": ["action"]}',
        '{"type": "unlock"}',
        '{"type": "reply", "text": ""}',
        '{"type": "reply", "text": 5}',
        '{"type": "reply", "text": "Hi", "action": "set-power"}',
        '{"type": "action", "capability": "home", "action": "set-power"}',
        '{"type": "action", "capability": "home", "action": "apply-scene", "parameters": {},'
        ' "source": "phrase"}',
        '{"type": "action", "capability": "home", "action": "a b", "parameters": {}}',
        '{"type": "action", "capability": "home", "action": "set-power", "parameters": []}',
    ],
)
def test_malformed_answers_are_refused(raw):
    with pytest.raises(InvalidModelOutputError):
        parse_output(raw)
    with pytest.raises(InvalidModelOutputError):
        consult(ScriptedProvider([raw]), HELLO, 5)


def test_an_answer_of_the_wrong_type_is_refused():
    with pytest.raises(InvalidModelOutputError):
        consult(ScriptedProvider([lambda: 42]), HELLO, 5)


def test_a_late_answer_is_never_used():
    finish = threading.Event()
    provider = ScriptedProvider([finish.wait, Reply("second")])

    with pytest.raises(ModelUnavailableError):
        consult(provider, HELLO, 0.01)
    finish.set()
    assert consult(provider, HELLO, 5) == Reply("second")


def test_errors_and_an_empty_script_reach_the_caller():
    provider = ScriptedProvider([ModelUnavailableError("stopped"), KeyError("bug"), None])

    with pytest.raises(ModelUnavailableError, match="stopped"):
        consult(provider, HELLO, 5)
    with pytest.raises(KeyError):
        consult(provider, HELLO, 5)
    assert consult(provider, HELLO, 5) is None
    with pytest.raises(ModelUnavailableError):
        consult(provider, HELLO, 5)
    assert provider.prompts == [HELLO] * 4


@pytest.mark.parametrize(
    "parameters",
    ["[" * 100_000, '{"a":' * 495 + "1" + "}" * 495, '{"a": [[[[[[1]]]]]]}', '{"a": 1, "a": 2}'],
    ids=["unfinished", "very deep", "deep", "repeated"],
)
def test_unusual_json_is_refused_and_not_raised_as_something_else(parameters):
    raw = f'{{"type": "action", "capability": "home", "action": "x", "parameters": {parameters}}}'
    with pytest.raises(InvalidModelOutputError):
        parse_output(raw)


@pytest.mark.parametrize("error", [ConnectionError, TimeoutError])
def test_a_lost_connection_means_the_model_is_unavailable(error):
    class Offline:
        name = "offline"

        def respond(self, prompt):
            raise error("secret address")

    with pytest.raises(ModelUnavailableError) as raised:
        consult(Offline(), Prompt("hello"), 5)

    assert "secret" not in str(raised.value)


def test_a_proposal_cannot_be_changed_after_it_is_checked():
    parameters = {"device_id": "bedroom-light", "power": False}
    proposal = ActionProposal("home", "set-power", parameters)
    parameters["power"] = True

    assert proposal.parameters["power"] is False
    with pytest.raises(TypeError):
        proposal.parameters["power"] = True
