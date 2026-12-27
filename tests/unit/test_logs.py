"""Logging writes UTF-8 to one file and can be set up again safely."""

import logging

import pytest

from mavis.config import Settings
from mavis.logs import configure_logging


@pytest.fixture
def settings(tmp_path):
    logger = logging.getLogger("mavis")
    before = (logger.handlers[:], logger.level, logger.propagate)
    logger.handlers.clear()
    yield Settings("INFO", tmp_path / "logs" / "mavis.log", tmp_path / "unused.sqlite3")
    for handler in logger.handlers:
        handler.close()
    logger.handlers[:], logger.level, logger.propagate = before


def test_module_loggers_write_to_the_file_and_not_the_screen(settings, capsys):
    configure_logging(settings)
    logging.getLogger("mavis.console").info("Ready \N{GRINNING FACE}")

    assert "Ready \N{GRINNING FACE}" in settings.log_path.read_text(encoding="utf-8")
    assert capsys.readouterr() == ("", "")


def test_setting_up_twice_does_not_repeat_lines(settings):
    configure_logging(settings)
    configure_logging(settings)
    logging.getLogger("mavis.console").info("once")

    assert settings.log_path.read_text(encoding="utf-8").count("once") == 1
