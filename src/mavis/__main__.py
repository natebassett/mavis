"""Starts Mavis: run ``mavis`` or ``python -m mavis``."""

from __future__ import annotations

import argparse
import sys
from functools import partial
from pathlib import Path

from mavis.app import create_orchestrator
from mavis.capabilities import IdentificationMethod, Requester
from mavis.config import Settings, load_settings
from mavis.console import run_console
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
            print(
                move_private_data(settings, Path(options.move_data or settings.old_database_path))
            )
    except StartupError as error:
        sys.exit(str(error))


def _talk(settings: Settings) -> None:
    """Run the conversation, as the only Mavis that uses this database."""
    refuse_to_start_without(settings)
    with only_user_of(settings.database_path):
        configure_logging(settings)
        run_console(partial(create_orchestrator(settings).process, requester=CONSOLE_USER))


if __name__ == "__main__":
    main()
