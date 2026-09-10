# MAVIS Test Strategy

MAVIS keeps deterministic automated tests separate from exploratory local checks. The standard runner does not require microphones, smart-home hardware, external services, a local LLM, or personal data.

## Test layers

| Layer | Location | Purpose |
| --- | --- | --- |
| Unit | `tests/unit/` | Verify one class, function, or data contract in isolation. |
| Integration | `tests/integration/` | Verify collaboration between MAVIS components using in-memory simulators. |
| Acceptance | `tests/acceptance/` | Verify a documented, user-visible scenario against simulated capabilities. |
| Manual | `tests/manual/` | Retain exploratory local scripts; never run automatically or in CI. |
| Support | `tests/support/` | Hold reusable fixtures and safe in-memory test adapters. |

## Commands

Run every automated layer from the repository root:

```powershell
python scripts/run_tests.py
```

Run one layer while developing:

```powershell
python scripts/run_tests.py --layer unit
python scripts/run_tests.py --layer integration
python scripts/run_tests.py --layer acceptance
```

## Scenario convention

Acceptance scenarios use a clear Given/When/Then structure in their test names, docstrings, and assertions:

```text
Given a known simulated state
When MAVIS receives one defined request
Then it returns the expected safe, inspectable outcome
```

Each scenario must be deterministic, use only fixture data, and assert both the visible result and the state or audit effect that matters to the user. Hardware-backed scenarios belong in a later deployment test plan; they must not replace these simulations.

## Adding a test

1. Put it in the narrowest appropriate layer.
2. Use in-memory fixtures from `tests/support` rather than external systems.
3. Give the scenario a stable, descriptive name.
4. Run `python scripts/run_tests.py` before merging.
5. Update this document if the test boundary or command changes.
