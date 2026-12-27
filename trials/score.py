"""Scores a language provider on a fixed set of phrases. Run ``uv run python trials/score.py``.

This is a measurement, not a test, so it is not part of the automatic checks.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from statistics import median

from mavis.home import HomeSimulator
from mavis.language import (
    ActionProposal,
    Clarification,
    ModelError,
    ModelProvider,
    PhraseProvider,
    Prompt,
    consult,
)

PHRASES = Path(__file__).with_name("phrases.json")
TIMEOUT_SECONDS = 60


def score(provider: ModelProvider) -> str:
    """Ask the provider every phrase and describe how it did.

    An action nobody asked for matters far more than a missed one, so these are listed.
    """
    phrases = json.loads(PHRASES.read_text(encoding="utf-8"))
    expected = [
        (text, ActionProposal("home", action, parameters))
        for text, action, parameters in phrases["commands"]
    ]
    expected += [(text, Clarification) for text in phrases["questions"]]
    expected += [(text, None) for text in phrases["no_action"]]

    right, seconds, failures, unwanted = 0, [], 0, []
    for text, wanted in expected:
        started = time.perf_counter()
        try:
            output = consult(provider, Prompt(text), TIMEOUT_SECONDS)
        except ModelError:
            output, failures = None, failures + 1
        seconds.append(time.perf_counter() - started)

        if isinstance(output, ActionProposal):
            right += output == wanted
            if output != wanted:
                unwanted.append(f"  {text!r} led to {output.action} {dict(output.parameters)}")
        elif wanted is Clarification:
            right += isinstance(output, Clarification)
        else:
            right += wanted is None

    return "\n".join(
        [
            f"{provider.name}: {right} of {len(expected)} right",
            f"Unusable answers: {failures}",
            f"Time per answer: {median(seconds):.3f}s typical, {max(seconds):.3f}s slowest",
            f"Wrong actions: {len(unwanted)}",
            *unwanted,
        ]
    )


if __name__ == "__main__":
    home = HomeSimulator.with_default_fixture()
    # To try a model, put its provider here.
    print(score(PhraseProvider(home.home, home.scenes)))
