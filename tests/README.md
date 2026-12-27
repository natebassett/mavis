# Tests

Run everything with `uv run pytest`, or one layer with `uv run pytest tests/unit`.

| Folder | Purpose |
| --- | --- |
| `unit/` | One module on its own |
| `integration/` | Several parts working together |
| `acceptance/` | What a user would see, including every conversation in [scenarios.md](../docs/scenarios.md) |
| `support/` | Fake capabilities shared by the tests |

Tests never use the internet, hardware, a real language model or your own data. Put a new test in the narrowest folder that fits. To test a new conversation, add it to `scenarios.md`.
