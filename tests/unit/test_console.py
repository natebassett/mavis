"""The console answers, survives errors, stops cleanly and keeps typed text private."""

import logging

import pytest

from mavis.console import run_console
from mavis.orchestrator import Orchestrator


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

    run_console(Orchestrator().process)

    output = capsys.readouterr().out
    assert "MAVIS: You said: hello" in output
    assert output.endswith("MAVIS shutting down.\n")


def test_blank_lines_are_ignored(type_lines, capsys):
    type_lines("", "   ", "exit")

    run_console(Orchestrator().process)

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
