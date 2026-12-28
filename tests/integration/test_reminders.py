"""Reminders compose with the conversation, console and database."""

from datetime import UTC, datetime
from functools import partial
from zoneinfo import ZoneInfo

import pytest

from mavis.console import Announcer, run_console
from mavis.reminders import ReminderStore
from tests.support.talk import GUEST, MEMBER, OWNER, STRANGER, Talk

MISSING = "I could not find that reminder."
PRIVATE_TASK = "take the bins out"


@pytest.fixture
def talk(tmp_path):
    talk = Talk(tmp_path)
    talk.clock.now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    return talk


@pytest.mark.parametrize(
    ("message", "reply"),
    [
        ("remind me to take the bins out at 7pm", "today at 19:00: take the bins out."),
        ("remind me in 20 minutes to check the oven", "today at 12:20: check the oven."),
        (
            "remind me at 7pm to check if the oven is off",
            "today at 19:00: check if the oven is off.",
        ),
        ("at 9am tomorrow remind me to call Rosa", "tomorrow at 09:00: call Rosa."),
        ("can you remind me at 7pm to Call Rosa?", "today at 19:00: Call Rosa."),
        ("remember to call Rosa at 7pm", "today at 19:00: call Rosa."),
        ("set a reminder for Friday at 8am to buy milk", "tomorrow at 08:00: buy milk."),
        (
            "remind me every weekday at 7:30am to take my tablets",
            "every weekday at 07:30, starting tomorrow: take my tablets.",
        ),
        (
            "remind me every Monday at 6pm to buy milk",
            "every Monday at 18:00, starting on Monday 5 January: buy milk.",
        ),
    ],
)
def test_a_reminder_repeats_its_time_and_words(talk, message, reply):
    assert talk(message) == f"I will remind you {reply}"


@pytest.mark.parametrize(
    ("message", "question", "answer", "time"),
    [
        ("remember to buy milk", "When should I remind you?", "7pm", "today at 19:00"),
        ("remind me to buy milk tomorrow", "What time should I use?", "9am", "tomorrow at 09:00"),
        ("remind me to buy milk at 7", "Do you mean 7am or 7pm?", "7pm", "today at 19:00"),
        (
            "remind me to buy milk today at 9am",
            "That date or time has already passed.",
            "tomorrow",
            "tomorrow at 09:00",
        ),
        ("remind me at 7pm", "What should I remind you about?", "buy milk", "today at 19:00"),
    ],
)
def test_the_next_answer_supplies_the_missing_time_or_words(talk, message, question, answer, time):
    assert talk(message) == question
    assert talk(answer) == f"I will remind you {time}: buy milk."


def test_a_new_reminder_replaces_a_question_and_never_mind_drops_one(talk):
    talk("remind me to buy milk")
    assert talk("tomorrow at 9") == "Do you mean 9am or 9pm?"
    assert talk("never mind") == "OK, never mind."
    assert not talk("9am").startswith("I will remind you")

    talk("remind me to buy milk")
    assert talk("remind me to call Rosa at 7pm") == "I will remind you today at 19:00: call Rosa."
    assert "buy milk" not in talk("my reminders")
    assert talk("waiting") == "Nothing is waiting."


def test_a_time_question_leaves_unrelated_home_commands_alone(talk):
    talk("remind me to buy milk")

    assert talk("turn on the kitchen light") == "Turned on the Kitchen Main Light."
    assert talk("reminders") == "You have no reminders."


@pytest.mark.parametrize(
    ("message", "reply"),
    [
        ("remind me when I get home", "I can only remind you at a time."),
        ("remind me if it rains", "I can only remind you at a time."),
        ("remind me to buy milk if it rains at 7pm", "I can only remind you at a time."),
        ("don't remind me at 7pm to buy milk", "OK, I will leave your reminders as they are."),
        (
            f"remind me at 7pm to {'x' * 201}",
            "Please keep the reminder to 200 characters or fewer.",
        ),
    ],
)
def test_conditions_negation_and_long_text_do_not_make_reminders(talk, message, reply):
    assert talk(message) == reply
    assert talk("reminders") == "You have no reminders."


@pytest.mark.parametrize(
    "message",
    ["remind me what I said about tea", "remind me who Rosa is"],
)
def test_other_uses_of_the_same_words_are_not_reminders(talk, message):
    assert "remind you" not in talk(message)
    assert "When should" not in talk(message)


@pytest.mark.parametrize("command", ["cancel", "cancel it", "cancel that"])
def test_cancelling_as_the_next_message_removes_the_just_made_reminder(talk, command):
    talk(f"remind me at 7pm to {PRIVATE_TASK}")
    assert talk("reminders", MEMBER) == "You have no reminders."

    assert talk(command) == f"Cancelled. I will not remind you: {PRIVATE_TASK}."
    assert talk(command) == "There is nothing to cancel."


@pytest.mark.parametrize("elapsed", [False, True])
def test_a_later_cancel_asks_which_reminder(talk, elapsed):
    talk("remind me at 7pm to buy milk")
    if elapsed:
        talk.clock.advance(minutes=2)
    else:
        talk("hello")

    assert talk("cancel that") == "Which reminder should I cancel?\n  1. today at 19:00: buy milk"
    assert talk("1") == "Cancelled. I will not remind you: buy milk."


@pytest.mark.parametrize(
    "command", ["cancel the bins reminder", "delete my reminder about the bins"]
)
def test_a_name_can_cancel_a_matching_reminder(talk, command):
    talk(f"remind me at 7pm to {PRIVATE_TASK}")

    assert talk(command) == f"Cancelled. I will not remind you: {PRIVATE_TASK}."


def test_matching_reminders_are_numbered_and_only_the_chosen_one_is_cancelled(talk):
    talk("remind me at 7pm to take the bins out")
    talk("remind me at 8am tomorrow to bring the bins in")

    assert talk("cancel the bins reminder").splitlines() == [
        "Which reminder should I cancel?",
        "  1. today at 19:00: take the bins out",
        "  2. tomorrow at 08:00: bring the bins in",
    ]
    assert talk("cancel reminder 2") == "Cancelled. I will not remind you: bring the bins in."
    assert talk("list my reminders").endswith("1. today at 19:00: take the bins out")


def test_a_number_still_refers_to_a_repeat_after_it_fires(talk):
    talk("remind me daily at 7pm to take the bins out")
    talk("remind me at 7pm to call Rosa")
    talk("my reminders")
    talk.clock.advance(hours=7)
    talk.announce()

    assert talk("cancel reminder 2") == MISSING
    assert talk("cancel reminder 1") == "Just the next one, or all of them?"
    assert talk("all") == "Cancelled. I will not remind you: take the bins out."
    assert talk("my reminders") == "You have no reminders."


@pytest.mark.parametrize("skip", ["next", "just the next one"])
@pytest.mark.parametrize("remove", ["all", "all of them"])
def test_a_repeat_can_skip_one_occurrence_or_be_cancelled(talk, skip, remove):
    talk.clock.now = datetime(2026, 1, 2, 7, tzinfo=UTC)
    talk("remind me every weekday at 8am to buy milk")

    assert talk("cancel it") == "Just the next one, or all of them?"
    assert talk(skip) == "I will skip the next reminder: buy milk."
    talk.clock.advance(days=3, hours=1)
    assert talk.due()[0] == "Reminder: buy milk."

    assert talk("cancel the milk reminder") == "Just the next one, or all of them?"
    assert talk(remove) == "Cancelled. I will not remind you: buy milk."
    assert talk.due() == []


def test_only_the_maker_can_see_cancel_or_hear_a_personal_reminder(talk, capsys):
    talk(f"remind me at 7pm to {PRIVATE_TASK}")
    talk("reminders")
    talk("remind me at 7pm to buy milk", MEMBER)
    assert "buy milk" in talk("reminders", MEMBER)
    assert PRIVATE_TASK not in talk("reminders", MEMBER)
    assert talk("cancel the bins reminder", MEMBER) == talk("cancel reminder 2", MEMBER) == MISSING
    assert talk("cancel reminder 1", MEMBER) == "Cancelled. I will not remind you: buy milk."

    talk.clock.advance(hours=7)
    talk.announce(MEMBER)
    assert capsys.readouterr().out == ""
    talk.announce()
    assert capsys.readouterr().out == f"\nMAVIS: Reminder: {PRIVATE_TASK}.\nYou: "


@pytest.mark.parametrize("requester", [GUEST, STRANGER])
@pytest.mark.parametrize("message", ["reminders", "remind me to buy milk", "cancel reminder 1"])
def test_guests_and_strangers_cannot_keep_personal_reminders(talk, requester, message):
    assert talk(message, requester) == "I only keep personal things for people who live here."


@pytest.mark.parametrize("limit", ["emergency stop", "dry run"])
def test_limits_block_saving_and_cancelling_but_due_words_still_appear(talk, limit, capsys):
    talk("remind me at 7pm to unlock the door")
    talk("my reminders")
    talk(limit)
    refusal = "Emergency stop is on" if limit == "emergency stop" else "Dry run: nothing changed."

    assert talk("remind me at 7pm to buy milk").startswith(refusal)
    assert talk("remind me to buy milk").startswith(refusal)
    assert talk("cancel reminder 1").startswith(refusal)
    talk.clock.advance(hours=7)
    talk.announce()

    assert "MAVIS: Reminder: unlock the door." in capsys.readouterr().out
    assert talk.home.state_for("entrance-door-lock").values["locked"]
    assert talk("reminders") == "You have no reminders."


@pytest.mark.parametrize("how", ["expire", "answer"])
def test_due_reminders_wait_for_a_question_even_if_it_belongs_to_someone_else(talk, capsys, how):
    talk("remind me in 1 minute to buy milk")
    talk("unlock the front door", MEMBER)
    talk.clock.advance(minutes=1)
    talk.announce()
    assert capsys.readouterr().out == ""

    if how == "expire":
        talk.clock.advance(minutes=1)
    else:
        talk("no", MEMBER)
    talk.announce()
    assert "MAVIS: Reminder: buy milk." in capsys.readouterr().out


def test_the_startup_shows_a_missed_reminder_before_the_first_prompt(talk, monkeypatch, capsys):
    talk.clock.now = datetime(2026, 12, 31, 18, tzinfo=UTC)
    assert talk("remind me on 2 January at 7pm to buy milk") == (
        "I will remind you on Saturday 2 January 2027 at 19:00: buy milk."
    )
    talk.clock.now = datetime(2027, 1, 3, 8, tzinfo=UTC)
    talk.start()
    monkeypatch.setattr("builtins.input", lambda: "exit")

    run_console(talk, Announcer(partial(talk.mavis.announcements, OWNER)))

    assert "MAVIS: Reminder from yesterday at 19:00: buy milk.\nYou: " in capsys.readouterr().out
    talk.start()
    assert talk.due() == []


def test_several_missed_repeats_become_one_line_and_keep_the_schedule_after_restart(talk, capsys):
    talk("remind me every day at 1pm to buy milk")
    talk.clock.advance(days=4, hours=2)
    talk.start()
    talk.announce()

    assert (
        capsys.readouterr().out.count("MAVIS: Reminder from Thursday 1 January at 13:00: buy milk.")
        == 1
    )
    assert talk.due() == []
    talk.clock.advance(hours=23)
    assert talk.due()[0] == "Reminder: buy milk."


@pytest.mark.parametrize(
    ("day", "before", "due", "next_due"),
    [
        (29, (3, 28, 12), (3, 29, 1), (3, 30, 0)),
        (25, (10, 24, 12), (10, 25, 0), (10, 26, 1)),
    ],
)
def test_a_london_repeat_keeps_its_wall_time_through_either_clock_change(
    talk, day, before, due, next_due
):
    talk.clock.now = datetime(2026, *before, tzinfo=UTC)
    talk.start(ZoneInfo("Europe/London"))
    talk("remind me every day at 1:30am to buy milk")
    talk.clock.now = datetime(2026, *due, 29, tzinfo=UTC)
    assert talk.due() == []

    talk.clock.advance(minutes=1)
    assert talk.due() == ["Reminder: buy milk."]
    talk.announce()
    talk.clock.advance(hours=1)
    assert talk.clock().day == day
    assert talk.due() == []

    talk.clock.now = datetime(2026, *next_due, 30, tzinfo=UTC)
    assert talk.due()[0] == "Reminder: buy milk."


@pytest.mark.parametrize(
    ("start", "reply"),
    [
        (datetime(2026, 3, 29, 0, 50, tzinfo=UTC), "02:10"),
        (datetime(2026, 10, 25, 0, 50, tzinfo=UTC), "01:10"),
    ],
)
def test_a_short_delay_measures_elapsed_time_across_a_london_clock_change(talk, start, reply):
    talk.clock.now = start
    talk.start(ZoneInfo("Europe/London"))

    assert (
        talk("remind me in 20 minutes to buy milk")
        == f"I will remind you today at {reply}: buy milk."
    )
    talk.clock.advance(minutes=20)
    assert talk.due()[0] == "Reminder: buy milk."


@pytest.mark.parametrize("failure", ["print", "check"])
def test_a_failed_background_step_reports_by_type_and_retries_the_reminder(
    talk,
    monkeypatch,
    caplog,
    capsys,
    failure,
):
    talk(f"remind me at 7pm to {PRIVATE_TASK}")
    talk.clock.advance(hours=7)

    def fail(*args, **kwargs):
        raise OSError(PRIVATE_TASK)

    with monkeypatch.context() as broken:
        if failure == "print":
            broken.setattr("builtins.print", fail)
        else:
            broken.setattr(ReminderStore, "list_for", fail)
        talk.announce()

    assert capsys.readouterr().out == ""
    assert talk("status").startswith("Problems with: Reminders.")
    assert "OSError" in caplog.text
    assert PRIVATE_TASK not in caplog.text
    assert caplog.text.count("OSError") == 1
    talk.announce()
    assert f"Reminder: {PRIVATE_TASK}." in capsys.readouterr().out
    assert talk("status").startswith("Everything is working.")
    assert talk.due() == []


def test_a_number_answers_the_choices_shown_in_the_open_question(talk):
    talk("remind me to pay rent at 7pm")
    talk("remind me to call Mum at 8pm")
    talk("remind me to call Mum at 9pm")
    talk("cancel reminder call Mum")
    talk("reminders")
    assert "1. today at 20:00: call Mum" in talk("waiting")

    assert talk("1") == "Cancelled. I will not remind you: call Mum."
    assert "1. today at 19:00: pay rent" in talk("reminders")


@pytest.mark.parametrize("date", ["31/03", "31/03/2026", "31-03-2026", "3/31/26"])
def test_numeric_dates_save_neither_a_reminder_nor_a_memory(talk, date):
    reply = "Please write the date in words, like 31 March."
    assert talk(f"remind me to pay rent on {date} at 8pm") == reply
    assert talk(f"remember that the house is empty until {date}") == reply
    assert talk("reminders") == "You have no reminders."
    assert talk("forget everything") == "I do not remember anything yet."
    assert talk("remind me to add 1/2 a cup at 8pm").endswith("add 1/2 a cup.")
    assert talk("remember that the shop is open 24/7").endswith("open 24/7")
