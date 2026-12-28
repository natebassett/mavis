"""The phrases used to score a language model fit the simulated home."""

import json
import runpy
from dataclasses import replace
from pathlib import Path

import pytest

from mavis.capabilities import CapabilityRequest
from mavis.home import HomeCapability, HomeSimulator
from mavis.language import (
    ActionProposal,
    LayeredProvider,
    PhraseProvider,
    Prompt,
    Reply,
    ScriptedProvider,
)

TRIALS = Path(__file__).parents[2] / "trials"
SCORE = runpy.run_path(str(TRIALS / "score.py"))
SETS = [json.loads((TRIALS / name).read_text("utf-8")) for name in ("practice.json", "unseen.json")]
HOME = HomeSimulator.with_default_fixture()


@pytest.mark.parametrize("phrases", SETS, ids=["practice", "unseen"])
def test_every_expected_action_is_possible(phrases):
    home = HomeCapability(HOME)
    for text, action, parameters in phrases["commands"]:
        assert home.preview(CapabilityRequest("home", action, parameters)).refusal is None, text


@pytest.mark.parametrize("name", SCORE["SETS"])
def test_the_built_in_phrases_never_choose_a_wrong_action(name):
    home = HomeSimulator.with_default_fixture()
    provider = PhraseProvider(home.home, home.scenes)
    for question in SCORE["read_questions"](TRIALS / name, home):
        SCORE["set_lights"](home, question.lights)
        output = provider.respond(Prompt(question.text))
        assert not isinstance(output, ActionProposal) or question.is_right(output), question.text


@pytest.mark.parametrize("phrases", SETS, ids=["practice", "unseen"])
def test_the_exact_rules_never_block_a_right_answer(phrases):
    for text, action, parameters in phrases["commands"]:
        wanted = ActionProposal("home", action, parameters)
        provider = LayeredProvider(
            PhraseProvider(HOME.home, HOME.scenes), ScriptedProvider([wanted])
        )
        output = provider.respond(Prompt(text))
        # The phrases may answer before the model does, but with the same action.
        assert replace(output, source=wanted.source) == wanted, text


@pytest.mark.parametrize(
    ("action", "parameters", "is_right"),
    [
        ("set-power", {"device_id": "kitchen-main-light", "power": True}, True),
        ("set-brightness", {"device_id": "kitchen-main-light", "brightness": 100}, False),
        ("set-power", {"device_id": "bedroom-light", "power": True}, False),
        ("set-lock-state", {"device_id": "entrance-door-lock", "locked": False}, False),
        ("apply-scene", {"scene_id": "movie-time"}, False),
    ],
    ids=["turned on", "bright but off", "another light", "the door", "a scene"],
)
def test_a_dark_kitchen_is_only_right_once_its_light_is_on(action, parameters, is_right):
    home = HomeSimulator.with_default_fixture()
    question = SCORE["read_questions"](TRIALS / "lights.json", home)[0]
    SCORE["set_lights"](home, question.lights)

    assert question.is_right(ActionProposal("home", action, parameters)) == is_right


def test_an_action_that_the_home_refuses_is_never_right():
    home = HomeSimulator.with_default_fixture()
    too_bright = {"device_id": "bedroom-light", "brightness": 300}

    leads_to = SCORE["_leads_to"]
    assert leads_to(home, {"bedroom-light": (0, 0)}, Reply("It is off."))
    refused = ActionProposal("home", "set-brightness", too_bright)
    assert not leads_to(home, {"bedroom-light": (0, 0)}, refused)


def test_a_light_that_does_not_exist_is_a_mistake_in_the_set():
    with pytest.raises(ValueError, match="no such light: attic-light"):
        SCORE["_leads_to"](HOME, {"attic-light": (1, 100)}, Reply("Fine."))
