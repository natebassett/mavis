# MAVIS

> A local-first personal assistant platform, built software-first and designed to become an always-on home assistant.

MAVIS (Multi-functional Artificial Virtual Intelligence System) is a long-term engineering project to create a private, extensible assistant that can grow from a dependable local software runtime into a home-hosted system. The project begins with the software foundations that can be built and tested today; dedicated hardware, voice endpoints, local models, and real smart-home devices are added only when they are available.

The goal is not to imitate a chatbot. MAVIS is being designed as a maintainable assistant platform with memory, explicit permissions, modular capabilities, and a controlled path to local AI models and home integration.

## Project status

Phases 1 and 2 of 7 are complete, and [Phase 3](docs/phase-3-plan.md) is planned. You can type to Mavis, and it controls a simulated house safely:

```text
You: turn on the light
MAVIS: Which one do you mean: Kitchen Main Light, Living Room Lamp or Bedroom Light?
You: the kitchen one
MAVIS: Turned on the Kitchen Main Light.
You: unlock the front door
MAVIS: This would unlock the Entrance Door Lock, which is high risk. Shall I go ahead?
You: no
MAVIS: Cancelled. I will not unlock the Entrance Door Lock.
You: remember that my sister is called Rosa
MAVIS: I will remember that: my sister is called Rosa
You: remind me every weekday at 7:30am to take my tablets
MAVIS: I will remind you every weekday at 07:30, starting tomorrow: take my tablets.
```

- **Understanding:** fixed phrases for the home, memories and controls, then an optional language model on your own computer for freer wording. It asks when a request is unclear.
- **Safety:** every action is previewed, judged by risk and by who is asking, approved if needed, and recorded. There is a dry run and an emergency stop.
- **Explanations:** `why` and `history` say what was done, for whom and why.
- **Memory:** saves facts on your computer, and finds them by word or, optionally, by meaning. You can see, correct and forget them, and each can have an end date.
- **Reminders:** once or repeating, shown while you use Mavis. One you missed appears the next time you start it.
- **Preferences:** what to call you, and how far to dim a light when you do not say.
- **Routines:** "when I say film night, dim the lamp to 20 and turn off the kitchen light" teaches a phrase of your own. If you turn it on, Mavis also notices what you often do together and offers to make it one.
- **Your documents:** "add my notes from ~/notes", then "what do my notes say about the boiler?" shows the passages and which file each came from.
- **Digital home:** a simulated house with lights, a switch, a lock, a sensor and scenes.

[Conversations Mavis must get right](docs/scenarios.md) has 41 examples, each run as a test. Still to come: voice, a dashboard and real devices. See the [roadmap](docs/roadmap.md) and [open issues](https://github.com/natebassett/mavis/issues).

## Product direction

MAVIS is intended to become:

- **Offline core:** conversation, memory, and local actions are intended to work without cloud AI or API keys once required software/model files are installed. Internet search is a separate optional tool, not a requirement for inference.
- **Local control:** personal data, memory, and model inference stay under the owner's control.
- **Safe by design:** high-impact actions require explicit approval and leave an auditable record.
- **Modular:** capabilities such as models, voice, device control, and integrations are replaceable adapters rather than hard-coded dependencies.
- **Software-first:** simulated interfaces and automated checks are built before physical hardware is required.
- **Evolvable:** code, prompts, tools, model configurations, and future fine-tuning adapters can be versioned, evaluated, upgraded, and rolled back.

The eventual home deployment will use a replaceable local model runtime. MAVIS will own the assistant experience around a chosen model—its tools, memory, policies, knowledge, and update process—rather than depend on training a frontier language model from scratch. The safe assistant loop came first, tested with a scripted model substitute, so a real model can be added without trusting it.

## Development milestones

1. **MAVIS Kernel** — dependable architecture, storage, routing, and boundaries.
2. **MAVIS Sandbox** — a safe conversation-to-action loop using simulated devices and a scripted provider, with an optional local-model trial.
3. **MAVIS Mind** — editable memory, taught routines, habits, reminders, and preferences.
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
      Conversation (orchestrator)
       |            |            |
  Memory gate   Language     Action service
  (SQLite,      provider     (preview, safety rules,
   search)      (phrases,     approval, audit trail)
                then a            |
                model)       Capability adapters
                             (simulated now; real
                              devices later)
```

The central rule is simple: MAVIS core code talks to capability interfaces, not directly to a microphone, model, light, lock, or cloud service. A simulated implementation can therefore be used during development and replaced by a real adapter later.

## Repository layout

```text
src/mavis/
  __main__.py      Starts Mavis
  app.py           Puts the parts together
  config.py        Settings
  logs.py          Logging setup
  console.py       Typed conversation loop
  diagnostics.py   Checks that every part is working
  intent.py        Recognises the kind of request
  manner.toml      The greeting, help text and other words of its own
  clock.py         The time and new IDs, replaceable in tests
  errors.py        The error that stops Mavis from starting
  validation.py    Checks shared by the packages below
  actions/         Safety rules, approval and the audit trail
  conversation/    Decides who answers each message, and what is waiting for a yes
  database/        The SQLite file, its upgrades, backup and lock
  capabilities/    The interface for anything Mavis can operate
  home/            The simulated house
  language/        Typed phrases, the local language model and its limits
  memory/          Memories, preferences and search
  reminders/       Saved reminders
  routines/        Taught routines, and habits that could become one
  documents/       Search in text files that a person chose
tests/             Unit, integration and acceptance tests
trials/            Measures how well a language model understands commands
docs/              Code guide, scenarios, roadmap, Phase 3 plan, ways of working, progress log
```

The [code guide](docs/code-guide.md) explains how each part works and why.

## Getting started

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
uv run mavis
```

Type `help` to see what you can say, and `exit` to stop.

Search by meaning is optional because it installs PyTorch, which is very large. The second command downloads the model once; after that it works offline.

```powershell
uv sync --extra semantic
uv run python -m mavis.memory.embeddings
```

A language model is optional too. It lets you say "it's too dark in the bedroom" instead of "turn on the bedroom light". Install [Ollama](https://ollama.com), then:

```powershell
ollama pull qwen3.5:4b
```

Add `LANGUAGE_MODEL=qwen3.5:4b` to `.env` and start Mavis again. `status` says whether the model is ready. With a 4 GB graphics card, answers take 2 to 5 seconds, or about 1.5 after [making it fit](docs/model-trial.md#making-it-fit-in-4-gb). [The trial](docs/model-trial.md) shows how well it understands.

Run the tests with `uv run pytest`. They need no hardware, model or internet. [Ways of working](docs/ways-of-working.md) covers branches, checks and issues.

## Configuration and privacy

The defaults work without any setup. To change them, copy `.env.example` to `.env`:

| Variable | Purpose | Default |
| --- | --- | --- |
| `LOG_LEVEL` | How much detail goes in the log | `INFO` |
| `DATABASE_PATH` | Another place for memories and the record of actions | your private data folder |
| `LANGUAGE_MODEL` | A model in Ollama that understands freer wording | none |

Mavis keeps your memories, the record of actions and the log in your computer's own data folder, not in the project:

| System | Folder |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Mavis` |
| Linux | `~/.local/share/mavis` |

That folder is not normally copied to the internet, but a project on your desktop can be. The log never contains what you type. If you set `DATABASE_PATH`, a relative path starts from the folder containing `.env`, and `status` warns you if it is inside a synced folder.

### Moving data from version 0.2.0

Version 0.2.0 kept its data inside the project. To move it:

1. Close Mavis.
2. If `.env` has a `DATABASE_PATH` line, delete the line.
3. Run `uv run mavis --move-data`. If your database was somewhere else, add its path to the end of the command.

Nothing is replaced, and the old file is deleted only after its copy has been checked. If the command is interrupted, run it again.

If the old folder was synced, the service may still have copies. Delete them on its website, then empty its recycle bin and check its version history. Mavis cannot do that for you.

## Scope discipline

MAVIS is deliberately ambitious, so additions must protect its foundation:

- Complete a small end-to-end slice before beginning a broad new subsystem.
- Keep physical-world effects behind explicit, tested permission checks.
- Treat the roadmap as a living document: revise scope at phase boundaries, then record the decision.
- Keep “train a foundation model from scratch” outside the critical path. Local models, retrieval, adapters, and evaluation provide meaningful ownership without blocking the platform.

## Author

Nathaniel Bassett — Software Engineering & Data Science
