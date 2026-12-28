"""English time phrases resolve against an explicit wall clock."""

from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from mavis.when import (
    Repeat,
    UnclearTimeError,
    When,
    describe_day,
    find_end_date,
    find_when,
    next_time,
    split_when,
    to_local,
    to_utc,
)

NOW = datetime(2026, 1, 2, 12, 15, 20, 1000)


@pytest.mark.parametrize(
    ("phrase", "elapsed"),
    [
        ("in 20 minutes", timedelta(minutes=20)),
        ("in an hour", timedelta(hours=1)),
        ("in half an hour", timedelta(minutes=30)),
        ("in 2 hours", timedelta(hours=2)),
        ("in an hour and a half", timedelta(minutes=90)),
        ("in 90 seconds", timedelta(seconds=90)),
        ("in twenty minutes", timedelta(minutes=20)),
        ("in forty five minutes", timedelta(minutes=45)),
        ("in fifty-nine minutes", timedelta(minutes=59)),
        ("in sixty minutes", timedelta(minutes=60)),
    ],
)
def test_short_delays_keep_the_precision_of_now(phrase, elapsed):
    """Short delays are measured from the given instant."""
    assert find_when(f"Call Rosa {phrase}", NOW) == When(NOW + elapsed, "Call Rosa")


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("in 3 days", datetime(2026, 1, 5, 12, 15)),
        ("in a week", datetime(2026, 1, 9, 12, 15)),
        ("at 7pm", datetime(2026, 1, 2, 19)),
        ("at 7:30 pm", datetime(2026, 1, 2, 19, 30)),
        ("at 7.30pm", datetime(2026, 1, 2, 19, 30)),
        ("at 19:00", datetime(2026, 1, 2, 19)),
        ("at 19:30", datetime(2026, 1, 2, 19, 30)),
        ("at 07:30", datetime(2026, 1, 3, 7, 30)),
        ("at 19", datetime(2026, 1, 2, 19)),
        ("at noon", datetime(2026, 1, 3, 12)),
        ("at midday", datetime(2026, 1, 3, 12)),
        ("at midnight", datetime(2026, 1, 3)),
        ("today at 7pm", datetime(2026, 1, 2, 19)),
        ("tonight at 7", datetime(2026, 1, 2, 19)),
        ("this evening at 7", datetime(2026, 1, 2, 19)),
        ("this afternoon at 3", datetime(2026, 1, 2, 15)),
        ("tomorrow morning at 9", datetime(2026, 1, 3, 9)),
        ("at 9am tomorrow", datetime(2026, 1, 3, 9)),
        ("on Friday at 9am", datetime(2026, 1, 9, 9)),
        ("on Friday at 7pm", datetime(2026, 1, 2, 19)),
        ("next Friday at 7pm", datetime(2026, 1, 9, 19)),
        ("on 3 January at noon", datetime(2026, 1, 3, 12)),
        ("on January 3rd at noon", datetime(2026, 1, 3, 12)),
        ("on 3 January 2027 at noon", datetime(2027, 1, 3, 12)),
        ("on 2027-01-03 at noon", datetime(2027, 1, 3, 12)),
        ("on 1 January at noon", datetime(2027, 1, 1, 12)),
        ("on 2 January at noon", datetime(2027, 1, 2, 12)),
        ("on 29 February at noon", datetime(2028, 2, 29, 12)),
    ],
)
@pytest.mark.parametrize("first", [True, False])
def test_a_time_can_go_at_either_end_of_a_request(phrase, expected, first):
    """The command keeps its capitalisation with a time at either end."""
    text = f"{phrase}, Call Rosa!" if first else f"Call  Rosa {phrase}."
    assert find_when(text, NOW) == When(expected, "Call Rosa")


@pytest.mark.parametrize(
    ("text", "at", "rest"),
    [
        ("Call Rosa, at 7pm, please.", datetime(2026, 1, 2, 19), "Call Rosa, please"),
        ("Call at 7pm, Rosa.", datetime(2026, 1, 2, 19), "Call, Rosa"),
        (
            "At 7pm call during tomorrow's lunch.",
            datetime(2026, 1, 2, 19),
            "call during tomorrow's lunch",
        ),
        (
            "At 7pm tell Rosa tomorrow is fine.",
            datetime(2026, 1, 2, 19),
            "tell Rosa tomorrow is fine",
        ),
        ("Meet at 7 Oak Street at 7pm", datetime(2026, 1, 2, 19), "Meet at 7 Oak Street"),
        ("Call Rosa at 7pm and 7pm", datetime(2026, 1, 2, 19), "Call Rosa"),
        ("İpek at 7pm", datetime(2026, 1, 2, 19), "İpek"),
    ],
)
def test_time_removal_preserves_the_words_of_the_request(text, at, rest):
    """Only the selected time words disappear."""
    assert find_when(text, NOW) == When(at, rest)


@pytest.mark.parametrize(
    ("phrase", "at", "repeat"),
    [
        ("every day at 8am", datetime(2026, 1, 3, 8), Repeat.DAILY),
        ("daily at 8am", datetime(2026, 1, 3, 8), Repeat.DAILY),
        ("every morning at 8", datetime(2026, 1, 3, 8), Repeat.DAILY),
        ("every morning 8", datetime(2026, 1, 3, 8), Repeat.DAILY),
        ("every weekday at 7:30am", datetime(2026, 1, 5, 7, 30), Repeat.WEEKDAYS),
        ("on weekdays at 7:30am", datetime(2026, 1, 5, 7, 30), Repeat.WEEKDAYS),
        ("every Monday at 6pm", datetime(2026, 1, 5, 18), Repeat.WEEKLY),
        ("on Mondays at 6pm", datetime(2026, 1, 5, 18), Repeat.WEEKLY),
    ],
)
def test_repeating_times_start_at_the_first_future_occurrence(phrase, at, repeat):
    """A repeating phrase identifies both the first time and its schedule."""
    assert find_when(f"Water the fern {phrase}", NOW) == When(at, "Water the fern", repeat)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "in the kitchen",
        "in 2019 I moved",
        "at home",
        "in time",
        "in no time",
        "at 7 Oak Street",
        "I may march in the sun",
        "Call at 7pm if Friday works for Rosa",
    ],
)
def test_ordinary_words_are_left_alone(text):
    """Non-time phrases and competing interior mentions leave the request alone."""
    assert find_when(text, NOW) is None


@pytest.mark.parametrize(
    ("phrase", "message"),
    [
        ("at 7", "Do you mean 7am or 7pm?"),
        ("at 07 close the door", "Do you mean 7am or 7pm?"),
        ("at 12", "Do you mean noon or midnight?"),
        ("at 7:30", "Do you mean 7:30am or 7:30pm?"),
        ("tomorrow", "What time"),
        ("tomorrow morning", "What time"),
        ("on Friday", "What time"),
        ("today at 9am", "already passed"),
        ("tonight at 9am", "already passed"),
        ("on 1 January 2026 at 7pm", "already passed"),
        ("at 25:00", "time does not exist"),
        ("at 13pm", "time does not exist"),
        ("at 7:75pm", "time does not exist"),
        ("on 31 February at noon", "date does not exist"),
        ("on 2027-02-29 at noon", "date does not exist"),
        ("in zero minutes", "greater than zero"),
        ("in -2 hours", "greater than zero"),
        ("in 999999999999999999 days", "next five years"),
        ("in 6 years", "next five years"),
        ("at 7pm and 8pm", "one time at a time"),
        ("every Monday and every day at 8am", "one time at a time"),
        ("in an hour at 7pm", "one time at a time"),
    ],
)
def test_unclear_times_ask_for_clarification(phrase, message):
    """Recognised invalid or ambiguous times produce a full sentence."""
    with pytest.raises(UnclearTimeError) as error:
        find_when(f"Call Rosa {phrase}", NOW)
    assert message in str(error.value)
    assert str(error.value)[-1] in ".?"


@pytest.mark.parametrize(
    ("phrase", "end"),
    [
        ("until today", date(2026, 1, 2)),
        ("till tomorrow", date(2026, 1, 3)),
        ("until Friday", date(2026, 1, 2)),
        ("until next Friday", date(2026, 1, 9)),
        ("until 3 January", date(2026, 1, 3)),
        ("until January 3rd", date(2026, 1, 3)),
        ("until 3 January 2027", date(2027, 1, 3)),
        ("until 2027-01-03", date(2027, 1, 3)),
        ("until the end of the week", date(2026, 1, 4)),
        ("until the end of the month", date(2026, 1, 31)),
        ("until the end of the year", date(2026, 12, 31)),
        ("just for a week", date(2026, 1, 8)),
        ("only for 3 days", date(2026, 1, 4)),
        ("only for two months", date(2026, 3, 1)),
    ],
)
def test_end_dates_give_the_last_day_the_memory_is_true(phrase, end):
    """A final end phrase leaves the original memory text."""
    text = f"The spare key is with Anna, {phrase}."
    assert find_end_date(text, NOW.date()) == (end, "The spare key is with Anna")


@pytest.mark.parametrize(
    "text",
    [
        "I worked there for 3 years",
        "The key is with Anna until 7pm",
        "Wait until the shop opens",
        "Anna had the key until Friday last time",
        "The key is with Anna until May",
        "I worked there for a week",
        "I work from Monday until Friday",
        "The key is with Anna from today until tomorrow",
        "I lived in Leeds until 3 May 2019",
        "The key was with Anna until 2026-01-01",
    ],
)
def test_other_phrases_do_not_end_a_memory(text):
    """Only complete and supported final phrases set an end date."""
    assert find_end_date(text, NOW.date()) is None


@pytest.mark.parametrize(
    ("phrase", "message"),
    [
        ("until 31 February", "date does not exist"),
        ("just for 0 days", "greater than zero"),
    ],
)
def test_invalid_end_dates_are_explained(phrase, message):
    """A recognisable but invalid end date raises a readable error."""
    with pytest.raises(UnclearTimeError, match=message):
        find_end_date(f"The key is with Anna {phrase}", NOW.date())


@pytest.mark.parametrize(
    ("repeat", "after", "expected"),
    [
        (Repeat.DAILY, datetime(2026, 1, 1, 7), datetime(2026, 1, 2, 7)),
        (Repeat.DAILY, datetime(2026, 1, 2, 7), datetime(2026, 1, 3, 7)),
        (Repeat.WEEKDAYS, datetime(2026, 1, 2, 7), datetime(2026, 1, 5, 7)),
        (Repeat.WEEKLY, datetime(2026, 1, 12, 7), datetime(2026, 1, 16, 7)),
        (Repeat.WEEKLY, datetime(2026, 1, 9, 6), datetime(2026, 1, 9, 7)),
    ],
)
def test_the_next_occurrence_uses_the_same_wall_time(repeat, after, expected):
    """The cutoff is strict and the repeat preserves the anchor time."""
    assert next_time(datetime(2026, 1, 2, 7), repeat, after) == expected


@pytest.mark.parametrize(
    ("wall", "utc", "returned_wall"),
    [
        (
            datetime(2026, 3, 29, 1, 30),
            datetime(2026, 3, 29, 1, 30, tzinfo=UTC),
            datetime(2026, 3, 29, 2, 30),
        ),
        (
            datetime(2026, 10, 25, 1, 30),
            datetime(2026, 10, 25, 0, 30, tzinfo=UTC),
            datetime(2026, 10, 25, 1, 30),
        ),
    ],
)
def test_london_uses_the_first_fold_and_moves_through_the_gap(wall, utc, returned_wall):
    """A missing time moves forward and a repeated time uses its first occurrence."""
    try:
        london = ZoneInfo("Europe/London")
    except ZoneInfoNotFoundError:
        pytest.skip("Europe/London zone data is unavailable")
    assert to_utc(wall, london) == utc
    assert to_local(utc, london) == returned_wall


@pytest.mark.parametrize("zone", [timezone(timedelta(hours=5, minutes=30)), None])
def test_an_unambiguous_wall_time_round_trips_through_utc(zone):
    """Explicit and computer zones both return an aware UTC datetime."""
    wall = datetime(2026, 1, 2, 12)
    utc = to_utc(wall, zone)
    assert utc.tzinfo is UTC
    assert to_local(utc, zone) == wall


@pytest.mark.parametrize(
    ("day", "description"),
    [
        (date(2025, 12, 30), "today"),
        (date(2025, 12, 31), "tomorrow"),
        (date(2026, 1, 2), "on Friday 2 January 2026"),
        (date(2025, 12, 27), "on Saturday 27 December"),
    ],
)
def test_day_descriptions_spell_out_the_date_and_include_a_different_year(day, description):
    """Days other than today and tomorrow include the date."""
    assert describe_day(day, date(2025, 12, 30)) == description


@pytest.mark.parametrize("text", ["on 31/03 at 8pm", "03/04/2027 at 8pm", "by 3-4-27 at 8pm"])
def test_a_date_in_numbers_is_asked_for_in_words(text):
    with pytest.raises(UnclearTimeError, match="write the date in words"):
        split_when(text)
    with pytest.raises(UnclearTimeError, match="write the date in words"):
        find_end_date("the house is empty until 31/03", NOW.date())


@pytest.mark.parametrize("text", ["add 1/2 a cup", "open 24/7", "flat 3-4", "call 12-34-56-78"])
def test_other_numbers_are_ordinary_words(text):
    assert split_when(text) == (text, ())


def test_a_date_that_does_not_end_a_memory_is_part_of_it():
    assert find_end_date("I was born on 12/05/1990", NOW.date()) is None
    assert find_end_date("the pass is valid until 2027-05-12", NOW.date())
