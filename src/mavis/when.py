"""Read English date and time phrases using a caller-supplied wall clock."""

import re
from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from enum import StrEnum
from unicodedata import category


class Repeat(StrEnum):
    """The supported reminder schedules."""

    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKLY = "weekly"


@dataclass(frozen=True, slots=True)
class When:
    """A time found in a sentence."""

    at: datetime
    rest: str
    repeat: Repeat | None = None
    wall: datetime | None = None


class UnclearTimeError(ValueError):
    """A full sentence explaining a problem with a time or date."""


_WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_MONTHS = (
    "January February March April May June July August September October November December"
).split()
_WEEKDAY = "|".join(day.lower() for day in _WEEKDAYS)
_MONTH = "(?:" + "|".join(month.lower() for month in _MONTHS) + ")"
_ORDINAL = r"[0-9]{1,2}(?:st|nd|rd|th)?"
_ANNUAL = rf"(?:{_ORDINAL} {_MONTH}|{_MONTH} {_ORDINAL})"
_DATE = rf"(?:[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}|{_ANNUAL}(?: [0-9]{{4}})?)"
# 3/4 is a day in March or in April, depending on the country, so it is never guessed.
_THREE_NUMBERS = r"[0-9]{1,2}([/-])[0-9]{1,2}\1[0-9]{2,4}"
_TWO_NUMBERS = r"[0-9]{1,2}/[0-9]{1,2}"
_UNCLEAR_DATE = re.compile(
    rf"(?<![\w/-])(?:{_THREE_NUMBERS}|(?:on|by|until|till|from) {_TWO_NUMBERS})(?![\w/-])", re.I
)
_UNCLEAR_END = re.compile(rf"\b(?:until|till) (?:{_THREE_NUMBERS}|{_TWO_NUMBERS})$", re.I)
_DATE_IN_WORDS = "Please write the date in words, like 31 March."
_DAY = rf"(?:today|tomorrow|(?:(?:on|next) )?(?:{_WEEKDAY})|(?:on )?{_DATE})"
_PART = "morning|afternoon|evening"
_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty".split()
_NUMBERS = {word: number for number, word in enumerate(_SMALL)}
_NUMBERS.update({word: number * 10 for number, word in enumerate(_TENS, 2)})
_NUMBER = (
    rf"(?:[+-]?[0-9]+|a|an|{'|'.join(_SMALL)}|sixty"
    rf"|(?:{'|'.join(_TENS[:4])})(?:[ -](?:{'|'.join(_SMALL[1:10])}))?)"
)
_UNITS = "days?|weeks?|months?|years?"
_AMOUNT = rf"{_NUMBER} (?:seconds?|minutes?|hours?|{_UNITS})"
_CLOCK = r"([0-9]+)(?:[:.]([0-9]+))?(?: *(am|pm))?"
_TOKENS = re.compile(
    rf"(?<![\w-])(?:(?P<relative>in (?:half an hour|an hour and a half|{_AMOUNT}))"
    rf"|(?P<schedule>daily|every (?:day|morning|weekday|{_WEEKDAY})"
    rf"|on (?:weekdays|(?:{_WEEKDAY})s))"
    rf"|(?P<day>tonight|(?:today|tomorrow|this) (?:{_PART})|{_DAY})"
    r"|(?P<clock>(?:at )?(?:noon|midday|midnight|[0-9]+(?:[:.][0-9]+)? *(?:am|pm)"
    r"|[0-9]+:[0-9]+)|at [0-9]+(?:\.[0-9]+)?|(?<=every morning )[0-9]+))(?![\w-])",
    re.I | re.ASCII,
)
_END = re.compile(
    rf"(?<!\w)(?:(?:until|till) (?P<day>{_DAY}|the end of the (?:week|month|year))"
    rf"|(?:just|only) for (?P<duration>{_NUMBER} (?:{_UNITS})))$",
    re.I | re.ASCII,
)
_BEGINS = re.compile(rf"\bfrom {_DAY},? *$", re.I | re.ASCII)
_JOIN = re.compile(r"[ ,;]*(?:(?:and|or)[ ,;]+)?", re.I)
_STREET = re.compile(
    r" (?:[\w'-]+ ){1,3}(?:street|road|lane|avenue|drive|close|way|place|court|terrace)\b",
    re.I,
)
_PASSED = "That date or time has already passed."
_ONE_TIME = "Please give me one time at a time."


def _clean(text: str) -> str:
    start, end = 0, len(text)
    while start < end and (text[start].isspace() or category(text[start]).startswith("P")):
        start += 1
    while end > start and (text[end - 1].isspace() or category(text[end - 1]).startswith("P")):
        end -= 1
    return " ".join(text[start:end].split())


def _read_date(phrase: str, today: date) -> date:
    phrase = phrase.removeprefix("on ")
    weekday = phrase.removeprefix("next ").title()
    try:
        if phrase in ("today", "tomorrow"):
            return today + timedelta(days=phrase == "tomorrow")
        if weekday in _WEEKDAYS:
            offset = (_WEEKDAYS.index(weekday) - today.weekday()) % 7
            return today + timedelta(days=offset or 7 * phrase.startswith("next "))
        if "-" in phrase:
            return date.fromisoformat(phrase)
        first, second, *year = phrase.split()
        month, day = (second, first) if first[0].isdigit() else (first, second)
        month, day = _MONTHS.index(month.title()) + 1, int(day.rstrip("stndrh"))
        if year:
            return date(int(year[0]), month, day)
        date(2000, month, day)
        for number in range(today.year, 10000):
            if (
                day <= monthrange(number, month)[1]
                and (candidate := date(number, month, day)) >= today
            ):
                return candidate
    except (ValueError, OverflowError):
        pass
    raise UnclearTimeError("That date does not exist.")


def _advance(start: datetime | date, phrase: str) -> datetime | date:
    if phrase in ("half an hour", "an hour and a half"):
        return start + timedelta(minutes=30 if phrase == "half an hour" else 90)
    number, unit = phrase.rsplit(" ", 1)
    if number in ("a", "an"):
        amount = 1
    elif number[-1].isdigit():
        digits = number.lstrip("+-").lstrip("0")
        amount = int(digits[:10] or "0") * (-1 if number.startswith("-") else 1)
    else:
        amount = sum(_NUMBERS[word] for word in number.replace("-", " ").split())
    if amount <= 0:
        raise UnclearTimeError("Please give an amount greater than zero.")
    unit = unit.rstrip("s") + "s"
    try:
        if unit in ("months", "years"):
            months = amount * (12 if unit == "years" else 1)
            if months <= 60:
                year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
                return start.replace(
                    year=year, month=month + 1, day=min(start.day, monthrange(year, month + 1)[1])
                )
        elif amount <= 5 * 366 * 86400:
            delta = timedelta(**{unit: amount})
            if delta <= timedelta(days=5 * 366):
                return start + delta
    except (OverflowError, ValueError):
        pass
    raise UnclearTimeError("Please choose a time within the next five years.")


def _clock(phrase: str, part: str) -> time:
    if phrase in ("noon", "midday", "midnight"):
        return time(0 if phrase == "midnight" else 12)
    hour, minute, suffix = re.fullmatch(_CLOCK, phrase).groups()
    if len(hour) > 2 or (minute is not None and len(minute) != 2):
        raise UnclearTimeError("That time does not exist.")
    value, minutes = int(hour), int(minute or 0)
    if minutes > 59 or value > 23 or (suffix and not 1 <= value <= 12):
        raise UnclearTimeError("That time does not exist.")
    if 1 <= value <= 12 and not (suffix or (minute and hour.startswith("0"))):
        if not part:
            if value == 12 and minute is None:
                raise UnclearTimeError("Do you mean noon or midnight?")
            label = f"{value}:{minute}" if minute else str(value)
            raise UnclearTimeError(f"Do you mean {label}am or {label}pm?")
        suffix = "am" if part == "morning" else "pm"
    return time(value % 12 + 12 * (suffix == "pm") if suffix else value, minutes)


def _blocks(text: str) -> list[list[re.Match[str]]]:
    blocks = []
    for match in _TOKENS.finditer(text):
        if match.lastgroup == "clock" and match[0].lower().removeprefix("at ").isdigit():
            if _STREET.match(text, match.end()):
                continue
        if blocks and _JOIN.fullmatch(text[blocks[-1][-1].end() : match.start()]):
            blocks[-1].append(match)
        else:
            blocks.append([match])
    edges = [block for block in blocks if block[0].start() == 0 or block[-1].end() == len(text)]
    return edges or (blocks if len(blocks) == 1 else [])


def _scheduled(
    phrases: dict[str, str],
    wall_now: datetime,
    now: datetime,
    instant: Callable[[datetime], datetime],
) -> tuple[datetime, Repeat | None]:
    today = wall_now.date()
    day, clock, schedule = (phrases.get(kind, "") for kind in ("day", "clock", "schedule"))
    part = day.rsplit(" ", 1)[-1]
    if part in _PART.split("|"):
        day = "tomorrow" if day.startswith("tomorrow") else "today"
    elif day == "tonight":
        part, day = "evening", "today"
    else:
        part = "morning" if schedule == "every morning" else ""
    if not clock:
        raise UnclearTimeError("What time should I use?")
    wall = _clock(clock, part)
    if schedule:
        if day:
            raise UnclearTimeError(_ONE_TIME)
        if schedule in ("daily", "every day", "every morning"):
            repeat, first = Repeat.DAILY, today
        elif "weekday" in schedule:
            repeat, first = Repeat.WEEKDAYS, today
        else:
            repeat = Repeat.WEEKLY
            first = _read_date(schedule.split()[-1].removesuffix("s"), today)
        start = datetime.combine(today, time.min) - timedelta(microseconds=1)
        at = next_time(datetime.combine(first, wall), repeat, start)
        return (at if instant(at) > now else next_time(at, repeat, at)), repeat

    first = _read_date(day, today) if day else today
    midnight = timedelta(days=clock == "midnight")
    at = datetime.combine(first + midnight, wall)
    if instant(at) > now and first >= today:
        return at, None
    if not day:
        return at + timedelta(days=1), None
    if day.removeprefix("on ").title() in _WEEKDAYS:
        return at + timedelta(days=7), None
    if re.fullmatch(_ANNUAL, day.removeprefix("on ")):
        later = _read_date(day, first + timedelta(days=1))
        return datetime.combine(later + midnight, wall), None
    raise UnclearTimeError(_PASSED)


def split_when(text: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Separate the remaining words from the recognised parts of a time phrase.

    Raises:
        UnclearTimeError: It has a date in numbers, such as 3/4.
    """
    text = _clean(text)
    if _UNCLEAR_DATE.search(text):
        raise UnclearTimeError(_DATE_IN_WORDS)
    blocks = _blocks(text)
    parts = tuple((match.lastgroup, match[0]) for block in blocks for match in block)
    for block in reversed(blocks):
        left = text[: block[0].start()].rstrip()
        right = text[block[-1].end() :].lstrip()
        if left.endswith(",") and right.startswith(","):
            right = right[1:].lstrip()
        text = left + ("" if right.startswith((",", ".", ";", ":", "!", "?")) else " ") + right
    return _clean(text), parts


def is_only_a_time(text: str) -> bool:
    """Whether a message is nothing but a time, such as "7pm" or "tomorrow morning"."""
    try:
        words, parts = split_when(text)
    except UnclearTimeError:
        return True
    return bool(parts) and not words


def find_when(text: str, now: datetime, *, zone: tzinfo | None = None) -> When | None:
    """Return the next time and remaining text, or raise for an unclear time.

    An aware clock yields a UTC time and keeps the nominal wall time for repeats.
    """
    rest, parts = split_when(text)
    if not parts:
        return None
    phrases = {}
    for kind, words in parts:
        phrase = words.lower().removeprefix("at ")
        if kind in phrases and phrases[kind] != phrase:
            raise UnclearTimeError(_ONE_TIME)
        phrases[kind] = phrase
    wall_now = to_local(now, zone) if now.tzinfo is not None else now

    def instant(wall: datetime) -> datetime:
        return to_utc(wall, zone) if now.tzinfo is not None else wall

    if "relative" in phrases:
        if len(phrases) > 1:
            raise UnclearTimeError(_ONE_TIME)
        phrase = phrases["relative"].removeprefix("in ")
        if re.search(rf"(?:{_UNITS})$", phrase):
            wall = _advance(wall_now, phrase).replace(second=0, microsecond=0)
            return When(instant(wall), rest)
        return When(_advance(now, phrase), rest)
    wall, repeat = _scheduled(phrases, wall_now, now, instant)
    return When(instant(wall), rest, repeat, wall if repeat and now.tzinfo else None)


def find_end_date(text: str, today: date) -> tuple[date, str] | None:
    """Return the inclusive last day and remaining text, or None if the text does not end.

    Raises:
        UnclearTimeError: It names a day that does not exist, or is in numbers, such as 3/4.
    """
    text = _clean(text)
    if _UNCLEAR_END.search(text):
        raise UnclearTimeError(_DATE_IN_WORDS)
    match = _END.search(text)
    # "I work from Monday until Friday" describes a week, not when this stops being true.
    if not match or _BEGINS.search(text, 0, match.start()):
        return None
    day = match["day"].lower() if match["day"] else ""
    if day == "the end of the week":
        end = today + timedelta(days=6 - today.weekday())
    elif day == "the end of the month":
        end = today.replace(day=monthrange(today.year, today.month)[1])
    elif day == "the end of the year":
        end = date(today.year, 12, 31)
    elif day:
        end = _read_date(day, today)
    else:
        end = _advance(today, match["duration"].lower()) - timedelta(days=1)
    if end < today:
        # "I lived there until 3 May 2019" is still true.
        return None
    return end, _clean(text[: match.start()])


def next_time(at: datetime, repeat: Repeat, after: datetime) -> datetime:
    """Return the first occurrence on the schedule strictly after the cutoff."""
    step = 7 if repeat == Repeat.WEEKLY else 1
    days = max(0, ((after - at).days // step + 1) * step)
    candidate = at + timedelta(days=days)
    if repeat == Repeat.WEEKDAYS and candidate.weekday() >= 5:
        candidate += timedelta(days=7 - candidate.weekday())
    return candidate


def to_local(moment: datetime, zone: tzinfo | None = None) -> datetime:
    """Convert an aware moment to naive wall time in the specified or local zone."""
    return moment.astimezone(zone).replace(tzinfo=None)


def to_utc(wall: datetime, zone: tzinfo | None = None) -> datetime:
    """Convert wall time to UTC, using the first overlap or moving through a gap."""
    if zone is not None:
        return wall.replace(tzinfo=zone, fold=0).astimezone(UTC)
    # The system zone can resolve both folds, but a skipped wall time cannot round-trip.
    candidates = [wall.replace(fold=fold).astimezone(UTC) for fold in (0, 1)]
    return min(
        (moment for moment in candidates if to_local(moment) == wall), default=max(candidates)
    )


def describe_day(day: date, today: date) -> str:
    """Describe a day in UK English, including its year when it differs."""
    offset = (day - today).days
    if near := {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(offset):
        return near
    result = f"on {_WEEKDAYS[day.weekday()]} {day.day} {_MONTHS[day.month - 1]}"
    return result if day.year == today.year else f"{result} {day.year}"
