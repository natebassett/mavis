"""Logging setup, done once when Mavis starts."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from mavis.config import Settings


def configure_logging(settings: Settings) -> None:
    """Send every ``mavis.*`` logger to one size-limited file.

    Logs must never contain what the user typed; see the code guide.
    """
    settings.log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        settings.log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))

    logger = logging.getLogger("mavis")
    logger.setLevel(settings.log_level)
    # Keep log lines out of the conversation on screen.
    logger.propagate = False
    for old_handler in logger.handlers[:]:
        logger.removeHandler(old_handler)
        old_handler.close()
    logger.addHandler(handler)
