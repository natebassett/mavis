"""Run MAVIS's deterministic automated test layers.

Manual exploratory scripts are intentionally excluded. Use --layer to run a
single layer locally, or omit it to run the complete automated suite.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_ROOT = PROJECT_ROOT / "tests"
LAYERS = ("unit", "integration", "acceptance")


def parse_arguments() -> argparse.Namespace:
    """Parse a requested test layer and output verbosity."""
    parser = argparse.ArgumentParser(description="Run MAVIS automated tests.")
    parser.add_argument(
        "--layer",
        choices=LAYERS,
        action="append",
        help="Run one or more test layers. Defaults to every automated layer.",
    )
    parser.add_argument(
        "--verbosity",
        type=int,
        choices=(0, 1, 2),
        default=2,
        help="unittest output verbosity (default: 2).",
    )
    return parser.parse_args()


def build_suite(layers: tuple[str, ...]) -> unittest.TestSuite:
    """Discover tests from the requested deterministic test layers."""
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    for layer in layers:
        suite.addTests(
            loader.discover(
                start_dir=str(TESTS_ROOT / layer),
                pattern="test_*.py",
                top_level_dir=str(PROJECT_ROOT),
            )
        )

    return suite


def main() -> int:
    """Run requested tests and return a conventional process exit code."""
    arguments = parse_arguments()
    requested_layers = tuple(arguments.layer or LAYERS)
    result = unittest.TextTestRunner(verbosity=arguments.verbosity).run(
        build_suite(requested_layers)
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
