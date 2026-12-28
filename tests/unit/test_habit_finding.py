"""Habits are changes made together, in order, on enough days."""

from datetime import date, datetime, time, timedelta

import pytest

from mavis.routines.finding import Change, find_habits

TODAY = date(2026, 3, 31)
EVENING = time(21, 0)
MINUTE = timedelta(minutes=1)


def run(days_ago, steps, start=EVENING, gap=MINUTE):
    """Changes made one after another on one day."""
    first = datetime.combine(TODAY - timedelta(days=days_ago), start)
    times = [first + gap * position for position in range(len(steps))]
    return [Change(at, at.date(), step) for at, step in zip(times, steps, strict=True)]


def runs(days_ago, steps, **timing):
    return [change for day in days_ago for change in run(day, steps, **timing)]


def counted(changes):
    """Return the days and chances of each habit, by its steps."""
    return {"".join(h.steps): (h.days, h.chances) for h in find_habits(changes, TODAY)}


def found(changes):
    return [habit.steps for habit in find_habits(changes, TODAY)]


def test_no_changes_give_no_habits():
    assert find_habits([], TODAY) == ()


@pytest.mark.parametrize(("days", "expected"), [(3, {}), (4, {"ab": (4, 4)})])
def test_a_habit_needs_four_different_days(days, expected):
    assert counted(runs(range(days), "ab")) == expected


@pytest.mark.parametrize(
    ("together", "alone", "offered"),
    # 9 of 13 is 69%, the closest to the limit from below that 28 days allow.
    [(7, 3, True), (9, 4, False)],
)
def test_the_first_step_must_lead_to_the_rest_on_70_percent_of_its_days(together, alone, offered):
    changes = runs(range(together), "ab") + runs(range(together, together + alone), "a")

    assert counted(changes) == ({"ab": (together, together + alone)} if offered else {})


@pytest.mark.parametrize(
    ("gap", "expected"),
    [
        (timedelta(minutes=5), [("a", "b")]),
        (timedelta(minutes=5, seconds=1), []),
    ],
)
def test_changes_must_be_within_five_minutes(gap, expected):
    assert found(runs(range(4), "ab", gap=gap)) == expected


def test_five_minutes_is_measured_from_the_first_change():
    changes = runs(range(4), "abc", gap=timedelta(minutes=3))

    assert found(changes) == [("a", "b"), ("b", "c")]


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        ("a", []),
        ("ab", [tuple("ab")]),
        ("abcde", [tuple("abcde")]),
        # Too long to offer whole, so every five of the six, in alphabetical order.
        ("abcdef", [tuple(s) for s in ("abcde", "abcdf", "abcef", "abdef", "acdef", "bcdef")]),
    ],
)
def test_a_habit_has_two_to_five_steps(steps, expected):
    assert found(runs(range(4), steps, gap=timedelta(seconds=30))) == expected


@pytest.mark.parametrize(
    ("days_ago", "offered"),
    [
        (range(24, 28), True),  # the oldest day counts
        (range(25, 29), False),  # the day before it does not
        (range(-1, 3), False),  # nor does tomorrow
    ],
)
def test_only_today_and_the_27_days_before_count(days_ago, offered):
    assert bool(found(runs(days_ago, "ab"))) is offered


@pytest.mark.parametrize(
    ("days_ago", "expected"),
    [
        (range(1, 5), {"ab": (4, 4)}),
        (range(24, 28), {"ab": (4, 4)}),
        # The first run starts too early, although it ends inside the 28 days.
        (range(25, 29), {}),
    ],
)
def test_a_run_past_midnight_belongs_to_the_day_it_started(days_ago, expected):
    changes = runs(days_ago, "ab", start=time(23, 59), gap=2 * MINUTE)

    assert counted(changes) == expected


def test_the_order_of_the_steps_matters():
    assert found(runs(range(2), "ab") + runs(range(2, 4), "ba")) == []


def test_other_changes_may_come_in_between():
    changes = [change for day, other in enumerate("wxyz") for change in run(day, f"a{other}b")]

    assert found(changes) == [("a", "b")]


@pytest.mark.parametrize(("others", "offered"), [(9, True), (10, False)])
def test_only_the_next_ten_changes_are_looked_at(others, offered):
    changes = []
    for day in range(4):
        # Different fillers each day, so that they cannot form habits of their own.
        fillers = [f"{day}-{number}" for number in range(others)]
        changes += run(day, ["a", *fillers, "b"], gap=timedelta(seconds=1))

    assert (("a", "b") in found(changes)) is offered


def test_a_day_counts_once_however_often_it_happens():
    changes = runs(range(3), "ab") + runs(range(3), "ab", start=time(8, 0))

    assert found(changes) == []


def test_a_step_appears_only_once_in_a_habit():
    assert found(runs(range(4), "aba")) == [("a", "b"), ("b", "a")]


def test_the_order_of_the_input_does_not_matter():
    changes = runs(range(4), "ba") + runs(range(4), "cd", start=time(8, 0))

    assert find_habits(changes, TODAY) == find_habits(reversed(changes), TODAY)
    assert found(changes) == [("b", "a"), ("c", "d")]


def test_changes_at_the_same_moment_keep_their_order():
    assert found(runs(range(4), "ba", gap=timedelta(0))) == [("b", "a")]


def test_more_steps_come_first_then_more_days():
    changes = (
        runs(range(4), "ab", start=time(7, 0))
        + runs(range(5), "cd", start=time(12, 0))
        + runs(range(4), "xyz")
    )

    assert found(changes) == [tuple("xyz"), ("c", "d"), ("a", "b")]


def test_part_of_a_longer_habit_is_left_out_even_if_it_happens_more_often():
    changes = runs(range(5), "abc") + runs(range(5, 7), "ac")

    assert found(changes) == [tuple("abc")]


@pytest.mark.parametrize(
    ("longer_days", "expected"),
    [(3, []), (2, [("a", "b")])],
    ids=["3 of 4 days", "2 of 4 days"],
)
def test_a_part_that_usually_leads_to_more_waits_for_the_whole(longer_days, expected):
    changes = runs(range(1, 1 + longer_days), "abc")
    changes += runs([0, *range(1 + longer_days, 4)], "ab")

    assert found(changes) == expected


def test_a_habit_knows_when_it_was_last_completed():
    changes = runs(range(1, 5), "ab") + run(0, "b")

    [habit] = find_habits(changes, TODAY)

    assert habit.last_at == run(1, "ab")[-1].at
