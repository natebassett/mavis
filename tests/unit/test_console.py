"""The console answers, survives errors, stops cleanly and keeps typed text private."""

import logging
from threading import Event, Thread

import pytest

from mavis.console import Announcer, run_console


@pytest.fixture
def type_lines(monkeypatch):
    """Queue typed lines; an exception in the list is raised instead of returned."""

    def queue(*lines):
        remaining = iter(lines)

        def fake_input(prompt=""):
            line = next(remaining)
            if isinstance(line, type):
                raise line
            return line

        monkeypatch.setattr("builtins.input", fake_input)

    return queue


@pytest.mark.parametrize("ending", ["exit", " QUIT ", "shutdown", EOFError, KeyboardInterrupt])
def test_console_stops_cleanly(type_lines, capsys, ending):
    type_lines("hello", ending)

    run_console(str.upper)

    output = capsys.readouterr().out
    assert "MAVIS: HELLO\n" in output
    assert output.endswith("MAVIS shutting down.\n")


def test_blank_lines_are_ignored(type_lines, capsys):
    type_lines("", "   ", "exit")

    run_console(str.upper)

    assert "MAVIS: " not in capsys.readouterr().out


def test_an_error_does_not_end_the_session_or_log_typed_text(type_lines, capsys, caplog):
    def respond(text):
        if text == "secret 1234":
            raise RuntimeError(f"could not handle {text}")
        return "fine"

    type_lines("secret 1234", "again", "exit")
    with caplog.at_level(logging.DEBUG, logger="mavis"):
        run_console(respond)

    assert "Something went wrong" in capsys.readouterr().out
    assert "RuntimeError" in caplog.text
    assert "secret" not in caplog.text


def test_an_announcement_appears_while_input_is_blocked(monkeypatch, capsys):
    reading = Event()
    shown = Event()

    def read():
        reading.set()
        assert shown.wait(2.5)
        return "exit"

    def announce():
        return [(1, "Reminder: buy milk.", shown.set)] if reading.is_set() else []

    monkeypatch.setattr("builtins.input", read)

    run_console(str.upper, Announcer(announce))

    assert "You: \nMAVIS: Reminder: buy milk.\nYou: " in capsys.readouterr().out


def test_a_line_that_was_not_printed_is_not_confirmed_and_only_the_first_failure_is_logged(
    monkeypatch, caplog
):
    confirmed, reports = [], []

    def fail(*args, **kwargs):
        raise OSError("secret")

    announcer = Announcer(lambda: [(1, "secret", lambda: confirmed.append(1))], reports.append)
    with monkeypatch.context() as broken:
        broken.setattr("builtins.print", fail)
        announcer.step()
        announcer.step()
    announcer.step()

    assert confirmed == [1]
    assert reports == [False, False, True]
    assert caplog.text.count("OSError while showing what is due.") == 1
    assert "secret" not in caplog.text


def test_nothing_appears_between_a_message_and_its_reply(monkeypatch, capsys):
    messages = iter(["hello"])
    checks = []

    def respond(text):
        # The other thread gets a chance to run, and must not take it.
        checks.clear()
        Event().wait(1.2)
        return "late" if checks else "HELLO"

    monkeypatch.setattr("builtins.input", lambda: next(messages, "exit"))

    run_console(respond, Announcer(lambda: checks.append(1) or []))

    assert "MAVIS: HELLO" in capsys.readouterr().out


def test_console_joins_the_worker_on_exit(monkeypatch, type_lines):
    joined = []

    class RecordingThread(Thread):
        def join(self):
            super().join(timeout=2)
            joined.append(not self.is_alive())

    monkeypatch.setattr("mavis.console.Thread", RecordingThread)
    type_lines("exit")

    run_console(str.upper, Announcer(lambda: []))

    assert joined == [True]


def test_a_failed_confirmation_retries_without_printing_again_or_blocking_others(capsys):
    reports = []
    pending = {1, 2}
    attempts = []

    def confirm_first():
        attempts.append(1)
        if len(attempts) < 3:
            raise OSError
        pending.remove(1)

    def due():
        lines = [(1, "first", confirm_first), (2, "second", lambda: pending.remove(2))]
        return [line for line in lines if line[0] in pending]

    announcer = Announcer(due, reports.append)
    for _ in range(3):
        announcer.step(show_prompt=False)

    assert capsys.readouterr().out.splitlines() == ["", "MAVIS: first", "MAVIS: second"]
    assert reports == [False, False, True]
    assert not pending
