# Ways of working

How a piece of work goes from an idea to finished code.

## Where things live

| What | Where |
| --- | --- |
| What Mavis will become, and in what order | [Roadmap](roadmap.md) |
| How the current phase will be built, and why | [Phase 4 plan](phase-4-plan.md) |
| Work that is planned, in progress or finished | [GitHub issues](https://github.com/natebassett/mavis/issues), one milestone per phase |
| What was finished when, and why decisions were made | [Progress log](progress-log.md) |
| How the code works | [Code guide](code-guide.md) |

## Branches

```text
main               Released versions only
└── development    Finished, tested work; the default branch
    └── feat/14-action-preview    One branch per issue
```

Name a branch `<type>/<issue number>-<short name>`. The types are `feat` (new behaviour), `fix` (a bug), `refactor` (same behaviour, better code), `docs` and `chore` (tooling).

## Finishing an issue

1. Pick an issue, or create one from the template.
2. Branch from `development`.
3. Write the code and its tests in small commits. Each commit makes one change and leaves the tests passing.
4. Run the checks below, then push. CI runs the same checks.
5. Merge into `development` with `Closes #<number>` in the message, once CI passes.
6. Tick the issue's acceptance criteria and add it to the progress log.

At the end of a phase, check the roadmap's exit criteria, merge `development` into `main` and tag a release.

## Checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

`uv run pre-commit install` sets up linting and formatting on every commit.

## Tests

| Folder | What belongs there |
| --- | --- |
| `tests/unit/` | One module on its own |
| `tests/integration/` | Several modules working together |
| `tests/acceptance/` | A complete scenario a user would recognise |
| `tests/support/` | Fakes shared between tests |

Run one layer with `uv run pytest tests/unit`. Tests never use the internet, real devices, a real model or your own data. Acceptance tests set up a known state, make a request, then check the result, and the state of anything it changed.

## Definition of done

- [ ] The issue's acceptance criteria are met.
- [ ] New behaviour and fixed bugs have tests.
- [ ] Lint, formatting and tests pass locally and in CI.
- [ ] Every module, class and public function has a short docstring.
- [ ] Comments explain why, in a line or two. Longer explanations go in the code guide.
- [ ] The code guide, README and roadmap still match the code.
- [ ] No passwords, keys, personal data, databases or logs are committed.
- [ ] The author can explain how it works without notes.
