"""Finds light and switch changes that are often made together."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import combinations

# Four weeks, so every weekday has had the same number of chances.
LOOK_BACK_DAYS = 28
# A single change is not worth a routine, and a long one is hard to check before agreeing to it.
MIN_STEPS = 2
MAX_STEPS = 5
# Changes further apart than this were probably not one piece of getting something done.
WINDOW = timedelta(minutes=5)
# Bounds the combinations to try when a flood of changes lands in one window.
MAX_LATER_CHANGES = 10
# Often enough to be a habit rather than a coincidence.
MIN_DAYS = 4
# The first step must usually lead to the rest; a whole percentage keeps the sum exact.
MIN_PERCENT = 70


@dataclass(frozen=True, slots=True)
class Change:
    """One change somebody asked for."""

    at: datetime
    day: date  # the local day, because clocks can be put back in the middle of one
    step: str  # what was done, as text that is equal when the same thing was asked for


@dataclass(frozen=True, slots=True)
class Habit:
    """Changes often made together, in the order they are made."""

    steps: tuple[str, ...]
    days: int  # how many different days they happened together
    chances: int  # how many days the first of them happened at all
    last_at: datetime  # when they were last completed


def find_habits(changes: Iterable[Change], today: date) -> tuple[Habit, ...]:
    """Find the changes that are often made together.

    Args:
        changes: Changes in any order, except that those at the same moment are taken in the
            order given. Those outside the look-back period are ignored.
        today: The last local day to look at.

    Returns:
        The habits, longest and most frequent first. A habit is left out if it is part of a
        longer one, or usually leads to more.
    """
    oldest = today - timedelta(days=LOOK_BACK_DAYS - 1)
    recent = sorted(
        (change for change in changes if oldest <= change.day <= today),
        key=lambda change: change.at,
    )
    step_days: defaultdict[str, set[date]] = defaultdict(set)
    run_days: defaultdict[tuple[str, ...], set[date]] = defaultdict(set)
    completed: dict[tuple[str, ...], datetime] = {}
    for index, first in enumerate(recent):
        # A run belongs to the day it starts on, even if it passes midnight.
        step_days[first.step].add(first.day)
        later = [
            change
            for change in recent[index + 1 : index + 1 + MAX_LATER_CHANGES]
            if change.at - first.at <= WINDOW
        ]
        # combinations() keeps the order, and allows other changes to come in between.
        for size in range(MIN_STEPS - 1, MAX_STEPS):
            for rest in combinations(later, size):
                steps = (first.step, *(change.step for change in rest))
                if len(set(steps)) == len(steps):
                    run_days[steps].add(first.day)
                    completed[steps] = max(completed.get(steps, rest[-1].at), rest[-1].at)

    habits = [
        Habit(steps, len(days), len(step_days[steps[0]]), completed[steps])
        for steps, days in run_days.items()
        if len(days) >= MIN_DAYS and len(days) * 100 >= len(step_days[steps[0]]) * MIN_PERCENT
    ]
    found = {habit.steps for habit in habits}
    # Offering part of a routine as well as the whole of it would only be noise. That includes a
    # part that usually leads to more, before the whole has happened on enough days itself.
    covered = {
        part
        for steps, days in run_days.items()
        if len(days) * 100 >= MIN_DAYS * MIN_PERCENT
        for size in range(MIN_STEPS, len(steps))
        for part in combinations(steps, size)
        if steps in found or len(days) * 100 >= len(run_days[part]) * MIN_PERCENT
    }
    return tuple(
        sorted(
            (habit for habit in habits if habit.steps not in covered),
            key=lambda habit: (-len(habit.steps), -habit.days, habit.steps),
        )
    )
