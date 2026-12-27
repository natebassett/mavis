"""Whatever someone asks Mavis to save is checked at the moment it is saved."""

from types import SimpleNamespace

import pytest

from mavis.actions import SafetyPolicy
from mavis.capabilities import Requester
from mavis.conversation import SaveGate
from mavis.home import HomeSimulator

OWNER = Requester("mavis-owner", "typed", 1.0)


@pytest.fixture
def limits():
    return SimpleNamespace(stopped=False, dry_run=False, has_traces=False)


@pytest.fixture
def gate(limits):
    policy = SafetyPolicy(HomeSimulator.with_default_fixture().home)
    return SaveGate(policy, limits, lambda: limits.has_traces)


def save(gate, requester=OWNER):
    done = []
    reply = gate.save(requester, "remember tea", lambda: done.append(1) or "Saved.")
    return reply, bool(done)


def test_the_owner_can_save(gate):
    assert save(gate) == ("Saved.", True)


def test_text_that_could_not_be_erased_is_mentioned(gate, limits):
    limits.has_traces = True

    assert save(gate)[0].startswith("Saved.\nSome erased text may still be in my files.")


@pytest.mark.parametrize(
    ("limit", "reply"),
    [
        ("stopped", "Emergency stop is on, so I did not save that."),
        ("dry_run", "Dry run: nothing changed. I would remember tea"),
    ],
)
def test_a_limit_that_starts_after_the_question_still_counts(gate, limits, limit, reply):
    assert gate.refusal(OWNER, "remember tea") is None

    setattr(limits, limit, True)

    assert save(gate) == (reply, False)


@pytest.mark.parametrize("requester", [Requester(), Requester("mavis-guest", "typed", 1.0)])
def test_other_people_cannot_save(gate, requester):
    reply, done = save(gate, requester)

    assert not done
    assert (
        reply == gate.not_for(requester) == "I only keep personal things for people who live here."
    )
