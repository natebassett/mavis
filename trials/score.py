"""Scores how well Mavis understands fixed sets of messages.

``uv run python trials/score.py`` scores the built-in phrases. Add a model's name, such as
``qwen3.5:4b``, to score the phrases and the model together, as Mavis uses them. This is a
measurement, not a test, so it is not part of the automatic checks.

Question after question can overheat a laptop until it switches itself off, so the script rests
between answers and stops if the graphics card gets too hot.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from statistics import median
from typing import NamedTuple
from urllib.request import Request, urlopen

from mavis.capabilities import CapabilityRequest
from mavis.home import DeviceCommand, HomeCapability, HomeSimulator
from mavis.language import (
    ActionProposal,
    Clarification,
    LayeredProvider,
    ModelError,
    ModelProvider,
    OllamaProvider,
    PhraseProvider,
    Prompt,
    consult,
)
from mavis.manner import load_manner

# Mavis was improved with the first set, so only the second shows how well it does on new messages.
# If you improve Mavis because of the second, move it into the first and write another.
# The third is about lights that are already on or off, and scores how bright it is afterwards.
SETS = ("practice.json", "unseen.json", "lights.json")
TIMEOUT_SECONDS = 60
OLLAMA = "http://127.0.0.1:11434"
REST_SECONDS = 6
# Looking at the temperature wakes the graphics card up, so look seldom while it is cooling.
COOLING_SECONDS = 20
# Degrees Celsius. A laptop may idle at just over 70 with a model loaded.
COOL, TOO_HOT = 74, 80


class Question(NamedTuple):
    """A message, how some lights are before it, and what counts as a right answer."""

    text: str
    lights: Mapping[str, tuple[bool, int]]
    is_right: Callable[[object], bool]


def read_questions(path: Path, home: HomeSimulator) -> list[Question]:
    """Read one set. ``home`` shows what an answer about a light would lead to."""
    phrases = {"commands": [], "questions": [], "no_action": [], "lights": []}
    phrases |= json.loads(path.read_text(encoding="utf-8"))
    return [
        *(
            Question(text, {}, partial(_is_action, ActionProposal("home", action, parameters)))
            for text, action, parameters in phrases["commands"]
        ),
        *(Question(text, {}, _is_a_question) for text in phrases["questions"]),
        *(Question(text, {}, _does_nothing) for text in phrases["no_action"]),
        *(
            Question(text, before, partial(_leads_to, home, levels))
            for text, before, levels in phrases["lights"]
        ),
    ]


def _is_action(wanted: ActionProposal, output: object) -> bool:
    """Whether this is the action wanted, no matter if the phrases or the model chose it."""
    return isinstance(output, ActionProposal) and replace(output, source=wanted.source) == wanted


def _is_a_question(output: object) -> bool:
    return isinstance(output, Clarification)


def _does_nothing(output: object) -> bool:
    return not isinstance(output, (ActionProposal, ModelError))


def _leads_to(home: HomeSimulator, wanted: Mapping[str, tuple[int, int]], output: object) -> bool:
    """Whether each light ends up between two levels, and nothing else changes.

    A light that is off has a level of 0, however bright it would be.
    """
    before = home.snapshot()
    if unknown := wanted.keys() - before.keys():
        raise ValueError(f"There is no such light: {', '.join(unknown)}.")
    if isinstance(output, ModelError):
        return False
    if isinstance(output, ActionProposal):
        request = CapabilityRequest(output.capability, output.action, output.parameters)
        # An action the home refuses changes nothing, but it is not what was asked for either.
        if not HomeCapability(home).execute(request).was_successful:
            return False
    for device_id, state in home.snapshot().items():
        if device_id in wanted:
            low, high = wanted[device_id]
            if not low <= state.values["power"] * state.values["brightness"] <= high:
                return False
        elif state != before[device_id]:
            return False
    return True


def set_lights(home: HomeSimulator, lights: Mapping[str, tuple[bool, int]]) -> None:
    """Put the whole home back as it was, except for these lights."""
    home.reset()
    for device_id, (is_on, brightness) in lights.items():
        home.perform_action(DeviceCommand(device_id, "set-brightness", {"brightness": brightness}))
        home.perform_action(DeviceCommand(device_id, "set-power", {"power": is_on}))


def score(provider: ModelProvider, home: HomeSimulator, path: Path, show_all: bool = False) -> None:
    """Ask the provider every message, and print how it did.

    An action nobody asked for matters far more than a missed one, so these are always listed.
    """
    questions = read_questions(path, home)
    right, seconds, failures, unwanted, others = 0, [], 0, [], []
    try:
        for text, lights, is_right in questions:
            set_lights(home, lights)
            started = time.perf_counter()
            try:
                output = consult(provider, Prompt(text), TIMEOUT_SECONDS)
            except ModelError as error:
                output, failures = error, failures + 1
            seconds.append(time.perf_counter() - started)

            correct = is_right(output)
            right += correct
            if isinstance(output, ActionProposal) and not correct:
                unwanted.append(f"  {text!r} led to {output.action} {dict(output.parameters)}")
            else:
                others.append(f"  {'right' if correct else 'WRONG'} {text!r} gave {output}")
            # Only a model takes this long, and only a model makes the computer hot.
            if seconds[-1] > 0.1:
                cool_down()
    finally:
        # This also runs when the heat limit ends the run, so the answers so far are not lost.
        print(f"\n{path.name}: {right} right of {len(seconds)} asked, out of {len(questions)}")
        print(f"Unusable answers: {failures}")
        if seconds:
            typical, slowest = median(seconds), max(seconds)
            print(f"Time per answer: {typical:.3f}s typical, {slowest:.3f}s slowest")
        print("\n".join([f"Wrong actions: {len(unwanted)}", *unwanted, *others * show_all]))


def temperature() -> int | None:
    """Return the graphics card's temperature, or None if it is not one that can be asked."""
    command = ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"]
    try:
        answer = subprocess.run(command, capture_output=True, text=True, timeout=10, check=True)
        return int(answer.stdout.split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def cool_down() -> None:
    """Rest until the graphics card is cool, and end the whole run if it is too hot to go on."""
    now = temperature()
    if now is not None and now >= TOO_HOT:
        raise SystemExit(f"Stopped: the graphics card is at {now} degrees. Let it cool first.")
    time.sleep(REST_SECONDS)
    while (now := temperature()) is not None and now > COOL:
        time.sleep(COOLING_SECONDS)


def unload(model: str) -> None:
    """Take the model out of memory, instead of leaving it there for five minutes."""
    body = json.dumps({"model": model, "keep_alive": 0}).encode()
    urlopen(Request(f"{OLLAMA}/api/generate", body), timeout=10).close()


def describe_memory() -> str:
    """Return what the loaded model occupies, as Ollama reports it."""
    with urlopen(f"{OLLAMA}/api/ps", timeout=5) as response:
        loaded = json.load(response)["models"]
    return "\n".join(
        f"Memory for {model['name']}: {model['size'] / 1e9:.1f} GB, "
        f"{model['size_vram'] / 1e9:.1f} GB of it on the graphics card"
        for model in loaded
    )


def main() -> None:
    """Score the provider named on the command line on every set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", nargs="?", help="a model that Ollama has, such as qwen3.5:4b")
    parser.add_argument("--alone", action="store_true", help="leave out the built-in phrases")
    parser.add_argument("--set", choices=SETS, help="score one set only")
    parser.add_argument("--show", action="store_true", help="show the other answers too")
    chosen = parser.parse_args()

    home = HomeSimulator.with_default_fixture()
    provider: ModelProvider = PhraseProvider(home.home, home.scenes)
    if chosen.model:
        model = OllamaProvider(
            chosen.model,
            home.home,
            home.scenes,
            timeout_seconds=TIMEOUT_SECONDS,
            tone=load_manner().tone,
            lights=home.describe_lights,
        )
        provider = model if chosen.alone else LayeredProvider(provider, model)
        if problem := model.problem():
            parser.exit(1, f"{problem}.\n")

    print(provider.name)
    try:
        for name in (chosen.set,) if chosen.set else SETS:
            if chosen.model:
                cool_down()
            score(provider, home, Path(__file__).with_name(name), chosen.show)
        if chosen.model:
            print(f"\n{describe_memory()}")
    finally:
        if chosen.model:
            unload(chosen.model)


if __name__ == "__main__":
    main()
