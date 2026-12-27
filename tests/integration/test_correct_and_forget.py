"""People can see, correct and erase what Mavis remembers about them."""

import shutil

import pytest

from mavis.capabilities import Requester
from mavis.database import backup_path_for
from mavis.language import ONLY_ASKED, Reply
from tests.support.old_database import make_old_database
from tests.support.talk import OWNER, STRANGER, Talk

LIST = "what do you know about me?"
GONE = "That memory has changed or gone since I showed it to you, so I left everything as it is."


def save_backup(talk):
    """Copy the database to where an upgrade leaves its backup."""
    path = talk.settings.database_path
    shutil.copyfile(path, backup_path_for(path))


@pytest.fixture
def talk(tmp_path):
    talk = Talk(tmp_path)
    talk("remember that I like tea")
    talk.clock.advance(days=1)
    talk("remember that the parcel is behind the red door")
    return talk


def test_the_list_says_where_each_memory_came_from(tmp_path):
    make_old_database(tmp_path / "mavis.sqlite3")
    talk = Talk(tmp_path)
    talk("remember that Anna has the key until Sunday")

    assert talk(LIST).splitlines() == [
        "I remember:",
        "  1. The boiler was serviced in May (saved on Tuesday 1 December)",
        "  2. I like tea (saved on Tuesday 1 December)",
        "  3. the spare key is under the blue pot (saved on Tuesday 1 December)",
        "  4. my sister is called Rosa (saved on Tuesday 1 December)",
        "  5. Anna has the key (you told me today, until the end of Sunday 4 January)",
    ]


@pytest.mark.parametrize(
    "message",
    ["correct 2 to I like green tea", "Hey Mavis, please change memory 2 to: I like green tea"],
)
def test_correcting_asks_and_then_keeps_only_the_new_words(talk, message):
    talk(LIST)

    question = talk(message)

    assert question == "This would change: I like tea\n  to: I like green tea\nShall I go ahead?"
    assert "I like tea " in talk(LIST)
    assert talk("yes") == "I have changed that to: I like green tea"
    line = "I like green tea (you told me yesterday, changed today)"
    assert line in talk(LIST)
    assert talk.files_with(b"I like tea") == []


def test_a_correction_keeps_the_last_day_unless_it_names_another(talk):
    talk("remember that I am away until Monday")
    talk(LIST)

    assert "to: I am in Rome (until the end of Monday 5 January)" in talk(
        "correct 1 to I am in Rome"
    )
    talk("no")
    talk("correct 1 to I am in Rome until tomorrow")

    assert talk("yes") == "I have changed that to: I am in Rome (until the end of tomorrow)"


def test_a_correction_cannot_repeat_another_memory(talk):
    talk(LIST)

    assert talk("correct 1 to i like TEA").startswith("I already know that")


@pytest.mark.parametrize(
    "message",
    [
        "forget 1",
        "please forget number 1",
        "delete memory 1",
        "forget about the parcel",
        "forget that the parcel is behind the red door",
        "forget what I said about the parcel",
        "forget the red door",
    ],
)
def test_forgetting_asks_and_then_erases_every_trace(talk, message):
    talk(LIST)

    question = talk(message)

    assert question == "This would forget: the parcel is behind the red door\nShall I go ahead?"
    assert talk.files_with(b"red door") == ["mavis.sqlite3"]
    assert talk("yes") == "I have forgotten that."
    assert talk.files_with(b"red door") == []
    assert "red door" not in talk(LIST)


def test_the_backup_from_before_an_upgrade_forgets_too(tmp_path):
    make_old_database(tmp_path / "mavis.sqlite3")
    talk = Talk(tmp_path)
    assert len(talk.files_with(b"blue pot")) == 2

    talk("forget about the blue pot")
    talk("yes")

    assert talk.files_with(b"blue pot") == []


@pytest.mark.parametrize(
    ("saved", "text", "messages"),
    [
        ("remind me to feed the zebra at 7pm", b"zebra", ["cancel the zebra reminder"]),
        ("call me Quentin", b"Quentin", ["reset my name"]),
        ("call me Quentin", b"Quentin", ["call me Sam"]),
        ("when I say quiet evening, turn off the lamp", b"quiet", ["remove routine quiet evening"]),
    ],
)
def test_other_things_people_take_back_leave_the_backup_too(tmp_path, saved, text, messages):
    talk = Talk(tmp_path)
    talk(saved)
    talk("yes")
    save_backup(talk)
    assert len(talk.files_with(text)) == 2

    for message in messages:
        talk(message)

    assert talk.files_with(text) == []


@pytest.mark.parametrize(
    ("saved", "message", "listed"),
    [
        ("remind me to feed the zebra at 7pm", "cancel the zebra reminder", "reminders"),
        ("call me Quentin", "forget my name", "preferences"),
        ("call me Quentin", "reset my preferences", "preferences"),
        ("when I say quiet evening, turn off the lamp", "remove routine quiet evening", "routines"),
        ("learn my habits", "forget my habits", "habits"),
    ],
)
def test_a_question_takes_nothing_back_but_a_polite_request_does(tmp_path, saved, message, listed):
    talk = Talk(tmp_path)
    talk(saved)
    talk("yes")
    before = talk(listed)

    assert talk(f"{message}?") == ONLY_ASKED
    assert talk(listed) == before

    assert talk(f"can you {message}?").startswith(("Cancelled.", "I have"))


def test_a_shown_reminder_leaves_the_backup_alone(tmp_path):
    talk = Talk(tmp_path)
    talk("remind me to feed the zebra in 5 minutes")
    save_backup(talk)
    talk.clock.advance(minutes=5)

    talk.announce()

    assert talk.files_with(b"zebra") == [backup_path_for(talk.settings.database_path).name]


def test_mavis_says_when_something_could_not_be_cleared(monkeypatch, tmp_path):
    make_old_database(tmp_path / "mavis.sqlite3")
    talk = Talk(tmp_path)
    talk("forget about the blue pot")
    with monkeypatch.context() as broken:
        broken.setattr("mavis.database.connection.delete_backup", lambda path: False)

        assert "Some erased text may still be in my files." in talk("yes")

    talk.start()
    assert talk.files_with(b"blue pot") == []


@pytest.mark.parametrize("answer", ["no", "never mind", "turn on the lamp"])
def test_anything_but_a_yes_keeps_the_memory(talk, answer):
    talk(LIST)
    talk("forget 2")

    reply = talk(answer)

    assert reply.startswith("OK, I kept that memory as it is.") or "Shall I go ahead?" in reply
    assert "I like tea" in talk(LIST)


def test_a_question_that_ran_out_keeps_the_memory(talk):
    talk(LIST)
    talk("forget 2")
    talk.clock.advance(minutes=2)

    assert talk("yes").startswith("Nothing is waiting")
    assert "I like tea" in talk(LIST)


@pytest.mark.parametrize(
    ("limit", "reply"),
    [
        ("emergency stop", "Emergency stop is on, so I did not {verb} that."),
        ("dry run", "Dry run: nothing changed. I would {verb}"),
    ],
)
@pytest.mark.parametrize(
    ("message", "verb"), [("forget 2", "forget"), ("correct 2 to x", "change")]
)
def test_a_limit_blocks_both_even_after_the_question(talk, limit, reply, message, verb):
    talk(LIST)
    talk(message)
    talk(limit)

    assert talk("yes") != "I have forgotten that."
    assert talk(message).startswith(reply.format(verb=verb))
    assert "I like tea" in talk(LIST)


def test_a_number_means_the_list_that_person_saw_last(talk):
    assert talk("forget 1").startswith("Please ask for the list first")
    talk(LIST)
    assert talk("forget 3") == "There is no number 3 in the list I showed you."
    assert talk("forget 0") == "There is no number 0 in the list I showed you."

    talk("remember that I have a dog")
    talk("what do you know about tea?")

    assert talk("forget 1").startswith("This would forget: I like tea\n")


def test_a_memory_that_changed_since_the_list_is_left_alone(talk):
    talk(LIST)
    talk("correct 2 to I like coffee")
    talk("yes")

    assert talk("forget 2") == talk("correct 2 to I like milk") == GONE
    assert "I like coffee" in talk(LIST)


def test_a_memory_that_ended_before_the_yes_is_not_changed(talk):
    talk("remember that Anna is here until today")
    talk.clock.now = talk.clock.now.replace(hour=23, minute=59)
    talk("correct 1 to Anna left") if talk(LIST) else None
    talk.clock.advance(minutes=1)

    assert talk("yes") == GONE
    assert "Anna" not in talk(LIST)


def test_several_matches_are_listed_and_everything_is_never_erased_at_once(talk):
    talk("remember that I like tea cake")

    which = talk("forget about tea")
    assert which.count("\n") == 3
    assert which.endswith(
        "Which one should I forget? Say 'forget' and a number, for example: forget 1."
    )
    assert talk("forget 2").startswith("This would forget: I like tea\n")
    talk("no")
    assert "I forget one thing at a time." in talk("forget everything you know about me")


def test_other_people_cannot_correct_or_forget(talk):
    talk(LIST)

    for person in (STRANGER, Requester("mavis-owner", "voice", 0.5)):
        for message in ("forget 1", "correct 1 to nothing", "forget about tea"):
            assert talk(message, person) == "I only keep personal things for people who live here."
    assert talk(LIST).count("\n") == 2


@pytest.mark.parametrize(
    "message",
    ["forget it", "don't forget 1", "forget about it", "delete 1", "change the lamp to 30"],
)
def test_other_messages_do_not_reach_the_memories(talk, message):
    talk(LIST)

    assert "This would forget" not in talk(message)
    assert "This would change" not in talk(message)


@pytest.mark.parametrize(
    "claim", ["I have forgotten that.", "Deleted it.", "Your reminder is gone."]
)
def test_the_model_cannot_claim_to_have_forgotten(tmp_path, claim):
    talk = Talk(tmp_path, [Reply(claim)])

    assert talk("please wipe my shopping list", OWNER).startswith("That message did not change")
