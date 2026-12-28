"""Mavis works with a language model behind the fixed phrases, and says when it is missing."""

import pytest

import mavis.app
from mavis.app import create_orchestrator
from mavis.capabilities import Requester
from mavis.config import Settings
from mavis.home import HomeSimulator
from mavis.language import Clarification, LayeredProvider, PhraseProvider, ScriptedProvider
from mavis.manner import load_manner

OWNER = Requester("mavis-owner", "typed", 1.0)
BEDROOM_ON = {
    "type": "action",
    "capability": "home",
    "action": "set-power",
    "parameters": {"device_id": "bedroom-light", "power": True},
}
UNLOCK = {
    "type": "action",
    "capability": "home",
    "action": "set-lock-state",
    "parameters": {"device_id": "entrance-door-lock", "locked": False},
}


@pytest.fixture
def settings(tmp_path):
    (tmp_path / "mavis.log").touch()
    return Settings("INFO", tmp_path / "mavis.log", tmp_path / "mavis.sqlite3", "a-model")


def start(settings, *lines):
    """Return a conversation, and the model that follows these lines when it is asked."""
    home, model = HomeSimulator.with_default_fixture(), ScriptedProvider(lines)
    provider = LayeredProvider(PhraseProvider(home.home, home.scenes), model)
    mavis = create_orchestrator(settings, simulator=home, provider=provider)
    return lambda text: mavis.process(text, OWNER), model


def test_the_model_completes_its_own_question(settings):
    say, model = start(settings, Clarification("Shall I turn on the bedroom light?"), BEDROOM_ON)

    assert say("I can hardly see in here") == "Shall I turn on the bedroom light?"
    assert say("yes") == "Turned on the Bedroom Light."
    assert model.prompts[1].question == "Shall I turn on the bedroom light?"
    assert model.prompts[1].earlier == ("I can hardly see in here",)


@pytest.mark.parametrize("answer", ["yes please", "go ahead", "ok", "do it"])
def test_any_plain_agreement_answers_the_models_question(settings, answer):
    say, _ = start(settings, Clarification("Shall I turn on the bedroom light?"), BEDROOM_ON)
    say("I can hardly see in here")

    assert say(answer) == "Turned on the Bedroom Light."


@pytest.mark.parametrize("answer", ["sure", "ok", "yes, unlock it", "yes?"])
def test_a_loose_agreement_neither_approves_nor_cancels_an_unlock(settings, answer):
    say, model = start(settings, UNLOCK)
    asked = say("let my friend in")

    assert say(answer) == f"I did not understand that. Please say 'yes' or 'no'.\n{asked}"
    assert len(model.prompts) == 1
    assert say("yes") == "Unlocked the Entrance Door Lock."


def test_a_suggested_unlock_still_waits_for_a_yes(settings):
    say, _ = start(settings, UNLOCK)

    assert "Shall I go ahead?" in say("let my friend in")
    assert "The Entrance Door Lock is locked." in say("is the door locked")


def test_the_model_never_hears_an_answer_to_an_approval(settings):
    say, model = start(settings, UNLOCK)
    say("let my friend in")

    assert say("yes") == "Unlocked the Entrance Door Lock."
    assert len(model.prompts) == 1


def test_a_model_in_the_settings_is_used_after_the_phrases(settings, monkeypatch):
    chosen = []

    class FakeOllama(ScriptedProvider):
        def __init__(self, name, home, scenes, *, timeout_seconds, tone):
            super().__init__([BEDROOM_ON])
            chosen.append((name, timeout_seconds, tone))

        def problem(self):
            return "Ollama is not running"

    monkeypatch.setattr(mavis.app, "OllamaProvider", FakeOllama)
    mavis_ = create_orchestrator(settings, model_timeout_seconds=5)

    assert mavis_.process("turn on the kitchen light", OWNER) == "Turned on the Kitchen Main Light."
    assert mavis_.process("I can hardly see in bed", OWNER) == "Turned on the Bedroom Light."
    report = mavis_.process("status", OWNER)
    assert report.startswith("Problems with: Understanding.")
    assert "Understanding: Ollama is not running, so I only know the built-in phrases" in report
    # The model gives up just before the orchestrator does.
    assert chosen == [("a-model", 4.5, load_manner().tone)]


def test_why_says_whether_the_model_chose_an_action(settings):
    say, _ = start(settings, BEDROOM_ON)
    chosen = "The language model worked that out from what was said."

    say("I can hardly see in here")
    assert chosen in say("why")

    say("turn off the bedroom light")
    assert chosen not in say("why")
