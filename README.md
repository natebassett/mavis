# MAVIS

> A local-first personal assistant platform, built software-first and designed to become an always-on home assistant.

MAVIS (Multi-functional Artificial Virtual Intelligence System) is a long-term engineering project to create a private, extensible assistant that can grow from a dependable local software runtime into a home-hosted system. The project begins with the software foundations that can be built and tested today; dedicated hardware, voice endpoints, local models, and real smart-home devices are added only when they are available.

The goal is not to imitate a chatbot. MAVIS is being designed as a maintainable assistant platform with memory, explicit permissions, modular capabilities, and a controlled path to local AI models and home integration.

## Project status

Phase 2 of 7 is in progress. The parts below work and are tested, but they are not joined into an assistant yet: the console currently repeats back what you type.

Working today:

- **Console:** starts Mavis and accepts typed input.
- **Intents:** recognises greetings, help, status, remember and recall requests.
- **Memory:** saves memories and preferences on your computer, with text search and optional search by meaning.
- **Capabilities:** one shared interface for anything Mavis can operate.
- **Digital home:** a simulated house with lights, a switch, a lock, a sensor and scenes.

Still to come: joining these into an assistant, permissions and approvals, a local language model, voice, a dashboard and real devices. See the [roadmap](docs/roadmap.md) and [open issues](https://github.com/natebassett/mavis/issues).

## Product direction

MAVIS is intended to become:

- **Offline core:** conversation, memory, and local actions are intended to work without cloud AI or API keys once required software/model files are installed. Internet search is a separate optional tool, not a requirement for inference.
- **Local control:** personal data, memory, and model inference stay under the owner's control.
- **Safe by design:** high-impact actions require explicit approval and leave an auditable record.
- **Modular:** capabilities such as models, voice, device control, and integrations are replaceable adapters rather than hard-coded dependencies.
- **Software-first:** simulated interfaces and automated checks are built before physical hardware is required.
- **Evolvable:** code, prompts, tools, model configurations, and future fine-tuning adapters can be versioned, evaluated, upgraded, and rolled back.

The eventual home deployment will use a replaceable local model runtime. MAVIS will own the assistant experience around a chosen model—its tools, memory, policies, knowledge, and update process—rather than depend on training a frontier language model from scratch. Phase 2 first builds a safe assistant loop using a scripted model substitute, with an optional lightweight local-model trial after those boundaries are tested. Deterministic CI does not require a downloaded model.

## Development milestones

1. **MAVIS Kernel** — dependable architecture, storage, routing, and boundaries.
2. **MAVIS Sandbox** — a safe conversation-to-action loop using simulated devices and a scripted provider, with an optional local-model trial.
3. **MAVIS Mind** — editable memory, routines, preferences, planning data, and personal context.
4. **MAVIS Interfaces** — simulated contracts for voice, rooms, devices, displays, and integrations.
5. **MAVIS Product** — dashboard/API, operations, backups, monitoring, update, and rollback workflows.
6. **MAVIS Home** — deployment to real always-on hardware, local models, and home devices.
7. **MAVIS Developer** — a later coding-assistant capability, added once suitable model hardware is available.

Each milestone has a defined outcome and remains useful after later hardware is added. The [roadmap](docs/roadmap.md) has the scope and exit criteria.

## Architecture

```text
Input adapters (typed now; voice later)
                |
          MAVIS runtime
                |
   Orchestration and intent routing
          |                 |
     Memory layer      Capability adapters
     (SQLite +         (simulated now; real
      semantic search)  devices/models later)
                |
       Logs, settings, and audit records
```

The central rule is simple: MAVIS core code talks to capability interfaces, not directly to a microphone, model, light, lock, or cloud service. A simulated implementation can therefore be used during development and replaced by a real adapter later.

## Repository layout

```text
src/mavis/
  __main__.py      Starts Mavis
  config.py        Settings
  logs.py          Logging setup
  console.py       Typed conversation loop
  orchestrator.py  Decides how to answer
  intent.py        Recognises the kind of request
  validation.py    Checks shared by capabilities and home
  capabilities/    The interface for anything Mavis can operate
  home/            The simulated house
  memory/          Memories, preferences and search
tests/             Unit, integration and acceptance tests
docs/              Code guide, roadmap, ways of working, progress log
```

The [code guide](docs/code-guide.md) explains how each part works and why.

## Getting started

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
uv run mavis
```

Type `exit`, `quit` or `shutdown` to stop.

Search by meaning is optional because it installs PyTorch, which is very large. The second command downloads the model once; after that it works offline.

```powershell
uv sync --extra semantic
uv run python -m mavis.memory.embeddings
```

Run the tests with `uv run pytest`. They need no hardware, model or internet. [Ways of working](docs/ways-of-working.md) covers branches, checks and issues.

## Configuration and privacy

The defaults work without any setup. To change them, copy `.env.example` to `.env`:

| Variable | Purpose | Default |
| --- | --- | --- |
| `LOG_LEVEL` | How much detail goes in the log | `INFO` |
| `DATABASE_PATH` | Where memories and preferences are saved | `data/mavis.sqlite3` |

Relative paths start from the folder containing `.env`. Your memories stay in `data/` and the log in `logs/`; both folders are ignored by Git. The log never contains what you type.

## Scope discipline

MAVIS is deliberately ambitious, so additions must protect its foundation:

- Complete a small end-to-end slice before beginning a broad new subsystem.
- Keep physical-world effects behind explicit, tested permission checks.
- Treat the roadmap as a living document: revise scope at phase boundaries, then record the decision.
- Keep “train a foundation model from scratch” outside the critical path. Local models, retrieval, adapters, and evaluation provide meaningful ownership without blocking the platform.

## Author

Nathaniel Bassett — Software Engineering & Data Science
