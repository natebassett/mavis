"""Starts Mavis: run ``mavis`` or ``python -m mavis``."""

from __future__ import annotations

import sys

from mavis.config import load_settings
from mavis.console import run_console
from mavis.logs import configure_logging
from mavis.orchestrator import Orchestrator


def main() -> None:
    """Load settings, set up logging and start the console."""
    # Piped output on Windows may not support emoji; replace them instead of failing.
    sys.stdout.reconfigure(errors="replace")
    configure_logging(load_settings())
    run_console(Orchestrator().process)


if __name__ == "__main__":
    main()
