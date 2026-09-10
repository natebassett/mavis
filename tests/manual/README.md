# Manual development checks

This directory contains the original exploratory scripts created during MAVIS Foundation work. They are useful for trying individual components against a local environment, but they are not part of the automated suite because several can create local database records or initialise a semantic model.

Run a script intentionally when investigating a component. Do not include these files in CI or in the standard test runner.

As components become stable, replace or supplement a manual check with deterministic tests in `tests/unit`, `tests/integration`, or `tests/acceptance`.
