"""Make, list and cancel personal reminders in conversation."""

import re
from collections.abc import Callable
from datetime import datetime, time, timedelta, tzinfo
from functools import partial

from mavis.capabilities import Requester
from mavis.clock import Clock
from mavis.conversation.just_now import JustNow
from mavis.conversation.saving import SaveGate
from mavis.conversation.topic import Topic, exact
from mavis.conversation.waiting import Question, WaitingPlace
from mavis.intent import IntentType, route
from mavis.language import ONLY_ASKED, clean, is_question
from mavis.reminders import MAX_TEXT, Reminder, ReminderStore
from mavis.when import (
    Repeat,
    UnclearTimeError,
    When,
    describe_day,
    find_when,
    next_time,
    split_when,
    to_utc,
)

_REQUEST = r"(?:remind me|remember to|(?:set|add|make|create) (?:me )?a reminder)\b"
_ADD = re.compile(rf"\b{_REQUEST}", re.I)
_NEGATED = re.compile(rf"(?:don't|do not|never) {_REQUEST}")
# "Remind me what I said about tea" asks for a memory.
_QUESTION = re.compile(r"(?:what|who|whose|where|which|why|how)\b", re.I)
_CONDITION = re.compile(r"\b(?:when|if|unless|whenever|once|as soon as)\b", re.I)
_CANCEL = re.compile(
    r"(?:cancel|delete) (?:(?:my |the )?reminder(?: (?:about )?(.*))?|(?:the |my )?(.*?) reminder)"
)
_MISSING = "I could not find that reminder."
_NEXT = "Just the next one, or all of them?"
_TimeParts = tuple[tuple[str, str], ...]


class ReminderTalk(Topic):
    """Handle personal reminders and turn due occurrences into lines to show."""

    about = re.compile(r"\bremind(?:ers?)?\b")

    def __init__(
        self,
        store: ReminderStore,
        gate: SaveGate,
        waiting: WaitingPlace,
        just_made: JustNow[Reminder],
        *,
        clock: Clock,
        zone: tzinfo | None = None,
    ) -> None:
        self._store = store
        self._gate = gate
        self._waiting = waiting
        self._just_made = just_made
        self._clock = clock
        self._zone = zone
        # The list each person saw last, so that a number means what they were looking at.
        self._lists: dict[str, tuple[Reminder, ...]] = {}
        # Whether the last attempt to show what was due worked.
        self.is_working = True
        self.commands = exact(
            {"reminders|my reminders|what reminders do i have|list my reminders": self._list}
        )

    def answer(self, text: str, requester: Requester) -> str | None:
        """Reply to a clear reminder request, or let another topic answer."""
        try:
            return self._answer(text, requester)
        except UnclearTimeError as error:
            return str(error)

    def _answer(self, text: str, requester: Requester) -> str | None:
        message = clean(text)
        if match := _CANCEL.fullmatch(message):
            if is_question(text):
                return ONLY_ASKED
            return self._cancel_matching(requester, match[1] or match[2] or "")
        if _NEGATED.match(message):
            return "OK, I will leave your reminders as they are."
        match = _ADD.search(text)
        if not match:
            return None
        prefix = clean(text[: match.start()])
        rest, leading = split_when(prefix)
        if rest:
            return None
        if reason := self._gate.not_for(requester):
            return reason
        body = text[match.end() :].strip(" ,:")
        if match[0].lower().endswith("a reminder"):
            body = re.sub(r"^for\s+", "", body, flags=re.I)
        words, trailing = split_when(body)
        if _QUESTION.match(words) and not (leading or trailing):
            return None
        condition = _CONDITION.search(body)
        # A time inside an if or when clause cannot set the reminder's time.
        if _CONDITION.match(words) or (
            condition and not leading and not split_when(body[: condition.start()])[1]
        ):
            return "I can only remind you at a time."
        return self._schedule(requester, _task(words), (*leading, *trailing))

    def cancel_that(self, requester: Requester) -> str | None:
        """Cancel the reminder this person just made, or ask which one, if they have any."""
        if self._gate.not_for(requester):
            return None
        if just_made := self._just_made.get(requester):
            return self._cancel(requester, just_made)
        reminders = self._store.list_for(requester.known_member_id)
        return self._choose(requester, reminders) if reminders else None

    def due(self, requester: Requester) -> tuple[tuple[str, Reminder], ...]:
        """Return due lines and their occurrences for this person."""
        if self._gate.not_for(requester):
            return ()
        now = self._clock()
        reminders = self._store.list_for(requester.known_member_id, due_by=now)
        return tuple((self._due_line(item, now), item) for item in reminders)

    def shown(self, requester: Requester, item: Reminder) -> None:
        """Clear a printed occurrence, moving a repeat past all missed occurrences."""
        if self._gate.not_for(requester):
            return
        member = requester.known_member_id
        if item.repeat is None:
            self._store.remove(member, item, was_shown=True)
            return
        now = self._clock()
        local_day = now.astimezone(self._zone).date()
        # Start at this day's first possible occurrence and compare instants across clock changes.
        start = datetime.combine(local_day, time.min) - timedelta(microseconds=1)
        wall = next_time(item.wall, item.repeat, max(item.wall, start))
        if to_utc(wall, self._zone) <= now:
            wall = next_time(wall, item.repeat, wall)
        self._store.move(member, item, to_utc(wall, self._zone), wall)

    def _due_line(self, item: Reminder, now: datetime) -> str:
        if now - item.due <= timedelta(minutes=1):
            return f"Reminder: {item.text}."
        return f"Reminder from {self._at(item.due, now).removeprefix('on ')}: {item.text}."

    def _schedule(
        self,
        requester: Requester,
        words: str,
        parts: _TimeParts,
    ) -> str:
        now = self._clock()
        try:
            when = find_when(" ".join(phrase for _, phrase in parts), now, zone=self._zone)
        except UnclearTimeError as error:
            question = str(error)
        else:
            if when and words:
                return self._save(requester, words, when, now)
            if when:
                return self._ask(
                    requester,
                    "What should I remind you about?",
                    partial(self._get_words, when),
                    takes_anything=True,
                )
            question = "When should I remind you?"
        return self._ask(requester, question, partial(self._get_time, words, parts))

    def _ask(
        self,
        requester: Requester,
        question: str,
        answer: Callable[[str, Requester], str | None],
        *,
        takes_anything: bool = False,
    ) -> str:
        if reason := self._gate.refusal(requester, "set a reminder."):
            return reason
        asked = Question(
            text=question, asked=requester, words=answer, takes_anything=takes_anything
        )
        return self._waiting.ask(asked, requester)

    def _get_time(
        self,
        words: str,
        previous: _TimeParts,
        text: str,
        requester: Requester,
    ) -> str | None:
        phrase = clean(text)
        if re.fullmatch(r"[0-9]{1,2}", phrase):
            phrase = f"at {phrase}"
        try:
            rest, parts = split_when(phrase)
        except UnclearTimeError as error:
            return str(error)
        if rest or not parts:
            return None
        kinds = {kind for kind, _ in parts}
        if kinds == {"clock"}:
            context = tuple(part for part in previous if part[0] in {"day", "schedule"})
            parts = (*context, *parts)
        elif kinds <= {"day", "schedule"}:
            parts = (*parts, *(part for part in previous if part[0] == "clock"))
        return self._schedule(requester, words, parts)

    def _get_words(self, when: When, text: str, requester: Requester) -> str | None:
        if text.endswith("?") or route(text) in {
            IntentType.GREETING,
            IntentType.GOODBYE,
            IntentType.HELP,
            IntentType.STATUS,
        }:
            return None
        return self._save(requester, _task(text), when, self._clock())

    def _save(self, requester: Requester, words: str, when: When, now: datetime) -> str:
        if not words:
            return "What should I remind you about?"
        if len(words) > MAX_TEXT:
            return f"Please keep the reminder to {MAX_TEXT} characters or fewer."
        if when.at <= now:
            return self._ask(
                requester,
                "That date or time has already passed.",
                partial(self._get_time, words, ()),
            )
        at = self._at(when.at, now)
        if when.repeat:
            day = self._day(when.at, now)
            at = f"{_schedule_name(when.repeat, when.wall)}, starting {day}"
        would = f"remind you {at}: {words}."

        def save() -> str:
            member = requester.known_member_id
            item = self._store.add(member, words, when.at, when.repeat, when.wall)
            if item is None:
                return "You already have 50 reminders. Cancel one before adding another."
            self._just_made.set(item, requester)
            return self._waiting.move_on(requester) + f"I will {would}"

        return self._gate.save(requester, would, save)

    def _at(self, due: datetime, now: datetime) -> str:
        wall = due.astimezone(self._zone)
        day = self._day(due, now)
        precision = "%H:%M:%S" if wall.second else "%H:%M"
        return f"{day} at {wall:{precision}}"

    def _day(self, due: datetime, now: datetime) -> str:
        return describe_day(*(moment.astimezone(self._zone).date() for moment in (due, now)))

    def _list(self, requester: Requester) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        reminders = self._store.list_for(requester.known_member_id)
        return self._numbered(requester, reminders, "Your reminders:")

    def _numbered(self, requester: Requester, items: tuple[Reminder, ...], heading: str) -> str:
        self._lists[requester.known_member_id] = items
        if not items:
            return "You have no reminders."
        now = self._clock()
        lines = [heading]
        for number, item in enumerate(items, 1):
            at = _schedule_name(item.repeat, item.wall) if item.repeat else self._at(item.due, now)
            lines.append(f"  {number}. {at}: {item.text}")
        return "\n".join(lines)

    def _choose(self, requester: Requester, items: tuple[Reminder, ...]) -> str:
        if reason := self._gate.refusal(requester, "cancel a reminder.", verb="cancel"):
            return reason
        question = self._numbered(requester, items, "Which reminder should I cancel?")
        return self._waiting.ask(
            Question(text=question, asked=requester, words=partial(self._get_number, items)),
            requester,
        )

    def _get_number(
        self, items: tuple[Reminder, ...], text: str, requester: Requester
    ) -> str | None:
        number = clean(text)
        if re.fullmatch(r"[0-9]+", number):
            return self._cancel_number(requester, items, int(number))
        return None

    def _cancel_number(self, requester: Requester, items: tuple[Reminder, ...], number: int) -> str:
        return self._cancel(requester, items[number - 1]) if 0 < number <= len(items) else _MISSING

    def _cancel_matching(self, requester: Requester, target: str) -> str:
        if reason := self._gate.not_for(requester):
            return reason
        member = requester.known_member_id
        if re.fullmatch(r"[0-9]+", target):
            return self._cancel_number(requester, self._lists.get(member, ()), int(target))
        items = self._store.list_for(member)
        if not target:
            return self._choose(requester, items) if items else "You have no reminders."
        target = _search_words(target)
        if not target.strip():
            return _MISSING
        matches = tuple(item for item in items if target in _search_words(item.text))
        if len(matches) > 1:
            return self._choose(requester, matches)
        return self._cancel(requester, matches[0]) if matches else _MISSING

    def _cancel(self, requester: Requester, item: Reminder) -> str:
        saved = self._store.list_for(requester.known_member_id)
        current = next((reminder for reminder in saved if reminder.id == item.id), None)
        if current is None:
            return _MISSING
        if current.repeat:
            if reason := self._gate.refusal(requester, "cancel a reminder.", verb="cancel"):
                return reason
            question = Question(
                text=_NEXT,
                asked=requester,
                words=partial(self._repeat_choice, current),
            )
            return self._waiting.ask(question, requester)
        return self._finish_cancel(requester, current)

    def _repeat_choice(self, item: Reminder, text: str, requester: Requester) -> str | None:
        answer = clean(text)
        if answer in {"next", "the next one"}:
            return self._finish_cancel(requester, item, skip=True)
        if answer in {"all", "all of them"}:
            return self._finish_cancel(requester, item)
        return None

    def _finish_cancel(self, requester: Requester, item: Reminder, *, skip: bool = False) -> str:
        def cancel() -> str:
            member = requester.known_member_id
            if skip:
                wall = next_time(item.wall, item.repeat, item.wall)
                changed = self._store.move(member, item, to_utc(wall, self._zone), wall)
                reply = f"I will skip the next reminder: {item.text}."
            else:
                changed = self._store.remove(member, item)
                reply = f"Cancelled. I will not remind you: {item.text}."
            notice = self._waiting.move_on(requester)
            return notice + (reply if changed else _MISSING)

        return self._gate.save(requester, "cancel a reminder.", cancel, verb="cancel")


def _task(words: str) -> str:
    """Return what to say when the time comes, without the word that led to it."""
    return re.sub(r"^(?:to|about|that)\b\s*", "", " ".join(words.split()), flags=re.I).rstrip(".!?")


def _schedule_name(repeat: Repeat, wall: datetime) -> str:
    day = {Repeat.DAILY: "day", Repeat.WEEKDAYS: "weekday", Repeat.WEEKLY: wall.strftime("%A")}
    return f"every {day[repeat]} at {wall:%H:%M}"


def _search_words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "
