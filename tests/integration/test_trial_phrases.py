"""The phrases used to score a language model fit the simulated home."""

import json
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
    ScriptedProvider,
)

TRIALS = Path(__file__).parents[2] / "trials"
SETS = [json.loads((TRIALS / name).read_text("utf-8")) for name in ("practice.json", "unseen.json")]
HOME = HomeSimulator.with_default_fixture()


@pytest.mark.parametrize("phrases", SETS, ids=["practice", "unseen"])
def test_every_expected_action_is_possible(phrases):
    home = HomeCapability(HOME)
    for text, action, parameters in phrases["commands"]:
        assert home.preview(CapabilityRequest("home", action, parameters)).refusal is None, text


@pytest.mark.parametrize("phrases", SETS, ids=["practice", "unseen"])
def test_the_built_in_phrases_never_choose_a_wrong_action(phrases):
    provider = PhraseProvider(HOME.home, HOME.scenes)
    wanted = {text: (action, parameters) for text, action, parameters in phrases["commands"]}
    for text in (*wanted, *phrases["questions"], *phrases["no_action"]):
        output = provider.respond(Prompt(text))
        if isinstance(output, ActionProposal):
            assert (output.action, dict(output.parameters)) == wanted.get(text), text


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
