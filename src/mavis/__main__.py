"""Starts Mavis: run ``mavis`` or ``python -m mavis``."""

from __future__ import annotations

import sys
from functools import partial

from mavis.app import create_orchestrator
from mavis.capabilities import IdentificationMethod, Requester
from mavis.config import load_settings
from mavis.console import run_console
from mavis.logs import configure_logging

# Whoever can type at this computer is treated as the owner.
CONSOLE_USER = Requester("mavis-owner", IdentificationMethod.TYPED, 1.0)


def main() -> None:
    """Load settings, set up logging and start the console."""
    # Piped output on Windows may not support emoji; replace them instead of failing.
    sys.stdout.reconfigure(errors="replace")
    settings = load_settings()
    configure_logging(settings)
    run_console(partial(create_orchestrator(settings).process, requester=CONSOLE_USER))


if __name__ == "__main__":
    main()
