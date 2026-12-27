"""The phrases used to score a language model fit the simulated home."""

import json
from pathlib import Path

from mavis.capabilities import CapabilityRequest
from mavis.home import HomeCapability, HomeSimulator
from mavis.language import ActionProposal, PhraseProvider, Prompt

PHRASES = json.loads(
    (Path(__file__).parents[2] / "trials" / "phrases.json").read_text(encoding="utf-8")
)
HOME = HomeSimulator.with_default_fixture()


def test_every_expected_action_is_possible():
    home = HomeCapability(HOME)
    for text, action, parameters in PHRASES["commands"]:
        assert home.preview(CapabilityRequest("home", action, parameters)).refusal is None, text


def test_the_built_in_phrases_never_choose_a_wrong_action():
    provider = PhraseProvider(HOME.home, HOME.scenes)
    wanted = {text: (action, parameters) for text, action, parameters in PHRASES["commands"]}
    for text in (*wanted, *PHRASES["questions"], *PHRASES["no_action"]):
        output = provider.respond(Prompt(text))
        if isinstance(output, ActionProposal):
            assert (output.action, dict(output.parameters)) == wanted.get(text), text
