"""One thing waits at a time, for two minutes, and only for the person who was asked."""

from datetime import UTC, datetime
from itertools import product

import pytest

from mavis.capabilities import Requester
from mavis.clock import ManualClock
from mavis.conversation import Question, WaitingPlace

OWNER = Requester("mavis-owner", "typed", 1.0)
MEMBER = Requester("rosa", "typed", 1.0)
STRANGER = Requester()


@pytest.fixture
def clock():
    return ManualClock(datetime(2026, 1, 1, tzinfo=UTC))


@pytest.fixture
def place(clock):
    return WaitingPlace(clock, lambda requester: requester.known_member_id is not None)


def make(kind, log):
    """Return a question of one kind, which notes what happens to it."""

    def note(event, reply):
        def answer(requester):
            log.append(f"{kind} {event}")
            return reply

        return answer

    parts = {"text": f"{kind}?", "asked": OWNER}
    if kind != "words":
        parts |= {"yes": note("yes", "Done."), "no": note("no", f"{kind} dropped.")}
    if kind == "words":
        parts |= {"words": lambda text, requester: None}
    if kind == "action":
        parts |= {"is_shared": True}
    if kind == "offer":
        parts |= {"is_offer": True, "moved_on": note("moved on", "")}
    return Question(**parts)


KINDS = ("action", "save", "words", "offer")


@pytest.mark.parametrize(("first", "second"), [*product(KINDS, KINDS)])
def test_a_new_question_replaces_the_old_one_and_is_shown(place, first, second):
    log = []
    place.ask(make(first, log), OWNER)

    shown = place.ask(make(second, log), OWNER)

    notice = {"action": "action dropped.\n", "save": "save dropped.\n"}.get(first, "")
    assert shown == f"{notice}{second}?"
    assert place.question_for(OWNER).text == f"{second}?"
    # An offer that was passed over has not been declined, and nothing was agreed to.
    assert log == {"offer": ["offer moved on"], "words": []}.get(first, [f"{first} no"])


@pytest.mark.parametrize("kind", KINDS)
def test_only_an_action_is_shared_with_the_household(place, kind):
    place.ask(make(kind, []), OWNER)

    assert (place.question_for(MEMBER) is not None) is (kind == "action")
    assert place.question_for(STRANGER) is None


@pytest.mark.parametrize("kind", KINDS)
def test_nobody_hears_what_someone_else_was_asked(place, kind):
    place.ask(make(kind, []), OWNER)

    shown = place.ask(Question(text="Which one?", asked=STRANGER), STRANGER)

    notice = "I have cancelled an earlier request.\n" if kind == "action" else ""
    assert shown == f"{notice}Which one?"
    assert place.question_for(OWNER) is None


@pytest.mark.parametrize("kind", KINDS)
def test_a_question_waits_for_two_minutes(place, clock, kind):
    log = []
    place.ask(make(kind, log), OWNER)

    clock.advance(seconds=119)
    assert place.question_for(OWNER)
    clock.advance(seconds=1)

    assert place.question_for(OWNER) is None
    assert place.is_empty
    assert place.move_on(OWNER) == ""
    assert log == []


def test_an_answered_question_is_gone(place):
    place.ask(make("save", []), OWNER)

    place.close()

    assert place.is_empty
