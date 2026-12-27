"""Starts Mavis: run ``mavis`` or ``python -m mavis``."""

from __future__ import annotations

import argparse
import sys
from functools import partial
from pathlib import Path

from mavis.app import create_orchestrator
from mavis.capabilities import IdentificationMethod, Requester
from mavis.config import Settings, load_settings
from mavis.console import Announcer, run_console
from mavis.database import move_private_data, only_user_of, refuse_to_start_without
from mavis.errors import StartupError
from mavis.logs import configure_logging

# Whoever can type at this computer is treated as the owner.
CONSOLE_USER = Requester("mavis-owner", IdentificationMethod.TYPED, 1.0)


def main() -> None:
    """Start the console, or do what a command line option asks."""
    # Piped output on Windows may not support emoji; replace them instead of failing.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="mavis", description="A private assistant for your home.")
    parser.add_argument(
        "--move-data",
        nargs="?",
        const="",
        metavar="OLD_DATABASE",
        help="move the data of version 0.2.0 out of the project folder, with Mavis closed",
    )
    options = parser.parse_args()
    try:
        settings = load_settings()
        if options.move_data is None:
            _talk(settings)
        else:
            named = Path(options.move_data) if options.move_data else None
            print(move_private_data(settings, named))
    except StartupError as error:
        sys.exit(str(error))


def _talk(settings: Settings) -> None:
    """Run the conversation, as the only Mavis that uses this database."""
    refuse_to_start_without(settings)
    with only_user_of(settings.database_path):
        configure_logging(settings)
        mavis = create_orchestrator(settings, warn_on_start=print)
        run_console(
            partial(mavis.process, requester=CONSOLE_USER),
            Announcer(partial(mavis.announcements, CONSOLE_USER), mavis.report_announcements),
        )


if __name__ == "__main__":
    main()
