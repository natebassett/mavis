# MAVIS Product Roadmap

## Purpose

This roadmap defines the software-first path for MAVIS: a local-first personal assistant platform that can be developed on current hardware, then deployed to an always-on home server when suitable hardware is available.

It is a living plan, not a promise to build every idea at once. Every phase must finish with a useful, tested outcome that remains valid in later phases.

## Design commitments

- **Offline core:** normal conversation, memory access, and local actions must work without cloud AI, API keys, or an internet connection once required software and model files are installed. Never silently fall back to cloud inference.
- **Optional internet tools:** internet search and page reading are explicit, separately enabled capabilities. They need a connection; the local language model itself does not. Define what query data may leave the machine.
- **Privacy and local control:** keep personal data, inference, and core operations under the owner's local control.
- **Safe action boundaries:** the language model or planner proposes actions; permissioned, deterministic code validates and performs them.
- **Hardware independence:** write against interfaces and test against simulations before connecting real hardware.
- **Replaceable intelligence:** model providers, prompts, retrieval, and future adapters are versioned components, not the MAVIS core.
- **Incremental delivery:** finish narrow vertical slices instead of building disconnected feature collections.

## How work is delivered

Each phase is a GitHub milestone, split into issues. Branches, checks and the definition of done are in [ways of working](ways-of-working.md); finished work and decisions are in the [progress log](progress-log.md).

---

## Phase 1 — MAVIS Kernel

**Goal:** establish the dependable software foundation of MAVIS.

### Current scope

- [x] Repository setup, `.gitignore`, and environment configuration.
- [x] Application logging and configuration manager.
- [x] Console background runtime.
- [x] Orchestrator, connected to intents and memory ([#17](https://github.com/natebassett/mavis/issues/17)).
- [x] Intent types, routing, and unknown-intent fallback.
- [x] SQLite memory database and preference storage.
- [x] Semantic embeddings and semantic memory search.

### Exit criteria

- The foundation is documented, repeatable to set up, and protected from sensitive-data commits.
- Core modules have clear responsibilities and do not depend on future hardware.

---

## Phase 2 — MAVIS Sandbox

**Goal:** make MAVIS a safe, demonstrable assistant in a completely simulated environment.

### Scope

- [x] Define capability interfaces for action execution, device state, and structured execution results.
- [x] Implement a capability registry, shared error types, and configuration validation.
- [x] Implement a simulated household: rooms, users, lights, locks, scenes, and routine device states.
- [x] Add an action lifecycle: plan, validate, request approval, execute, and record a result.
- [x] Add risk classification, permission rules, confirmation flows, dry-run mode, and an emergency stop.
- [x] Add a timestamped audit/event trail with human-readable explanations and correlation identifiers.
- [x] Add resettable simulation state, deterministic time, scenario fixtures, and simulated failure modes.
- [x] Define a `ModelProvider` boundary with a fake scripted implementation for deterministic development and CI.
- [x] Define the memory-context boundary needed by actions; richer personal memory remains Phase 3 work.
- [x] Build an end-to-end assistant loop connecting conversation, intent/model proposals, memory context, clarification, permission decisions, simulated capabilities, and result explanations.
- [x] Create a formal automated unit, integration, and acceptance test suite.
- [x] Add continuous integration for deterministic automated tests.
- [x] Extend the console with useful help, status, pending-approval, cancellation, and diagnostic output.
- [x] Optionally evaluate a lightweight local model on existing hardware; keep this outside the required Phase 2 exit gate.

### Planned delivery streams

Phase 2 is split into streams. Each one includes its own tests and documentation, and is merged before any stream that depends on it begins.

| Order | Stream | Outcome | Depends on | Status |
| ---: | --- | --- | --- | --- |
| 1 | Capability framework ([#4](https://github.com/natebassett/mavis/issues/4)) | Stable contracts for capabilities, requests, results, errors, and registration. | MAVIS Kernel | Complete |
| 2 | Test harness ([#5](https://github.com/natebassett/mavis/issues/5)) | Test layout, fixtures, scenario conventions, integration checks, and CI. | MAVIS Kernel | Complete |
| 3 | Digital home ([#6](https://github.com/natebassett/mavis/issues/6)) | Simulated rooms, users, devices, scenes, and deterministic state changes. | Capability framework, test harness | Complete |
| 4 | Action lifecycle ([#18](https://github.com/natebassett/mavis/issues/18)) | Structured planning, validation, execution, and result handling. | Capability framework, digital home | Complete |
| 5 | Safety policy ([#19](https://github.com/natebassett/mavis/issues/19)) | Risk levels, confirmations, permissions, dry-run, and emergency-stop rules. | Action lifecycle | Complete |
| 6 | Audit events ([#20](https://github.com/natebassett/mavis/issues/20)) | Inspectable event history, explanations, and action correlation. | Action lifecycle, safety policy | Complete |
| 7 | Simulation tools ([#21](https://github.com/natebassett/mavis/issues/21)) | State reset, deterministic clock, fixtures, and fault injection. | Digital home, test harness | Complete |
| 8 | Model-provider contract ([#22](https://github.com/natebassett/mavis/issues/22)) | Replaceable model interface and a fake scripted provider for tests. | Capability framework | Complete |
| 9 | Memory contract ([#23](https://github.com/natebassett/mavis/issues/23)) | Explicit action-to-memory context and storage boundary. | Capability framework | Complete |
| 10 | Assistant loop ([#24](https://github.com/natebassett/mavis/issues/24)) | Conversation-to-action composition: clarify ambiguous requests, handle approvals/cancellation, execute validated proposals, and explain actual results. | Safety policy, audit events, simulation tools, model-provider contract, memory contract | Complete |
| 11 | Diagnostics ([#25](https://github.com/natebassett/mavis/issues/25)) | Help/health/status output, pending-action inspection, configuration checks, and developer diagnostics. | Assistant loop, audit events | Complete |
| 12 | Local-model pilot ([#26](https://github.com/natebassett/mavis/issues/26)) | Optional lightweight local-provider evaluation: paraphrases, clarification, invalid proposals, latency, and offline behaviour. | Assistant loop, diagnostics | Complete ([results](model-trial.md)) |

The initial sequence is deliberate: it creates the shared contracts and quality infrastructure before behaviour is added. This allows real devices, voice, model runtimes, dashboards, and future coding tools to replace adapters rather than restructure the assistant core.

The fake provider proves safe orchestration, not natural-language understanding. The optional pilot measures whether a real local model can interpret varied phrases reliably. Choose its model and runtime using the available machine's memory and measured performance; no specific model, cloud account, or always-on server is a Phase 2 prerequisite.

The model-provider contract must distinguish a conversational reply, a clarification request, and a structured action proposal. Proposals are untrusted input: validate schemas, targets, and parameters, then apply permissions before execution. Invalid output, timeouts, or an unavailable model must never trigger an action. The provider does not execute devices or approve its own proposals.

For the optional pilot, record model/runtime versions, hardware, memory use, first-response and total-response latency, and results on a fixed set of paraphrases and ambiguous requests. Compare intended actions with validated proposals and resulting state. Keep model evaluations opt-in and separate from deterministic CI; do not treat a model's fluent reply as proof that an action succeeded. Model installation is deliberate setup, not an implicit network download during offline operation.

### Digital home section log

- [x] **2a.1** — Define validated, immutable household, room, member, device, and device-state domain models.
- [x] **2a.2** — Add deterministic home fixtures and initial device-state baselines.
- [x] **2a.3** — Add an in-memory simulator for querying and changing simulated state.
- [x] **2a.4** — Add device action rules and typed validation failures.
- [x] **2a.5** — Expose the simulator through the MAVIS capability framework.
- [x] **2a.6** — Add validated, multi-device simulated scenes.
- [x] **2a.7** — Complete digital-home integration and acceptance scenarios.
- [x] **2a.8** — Document the completed simulation contract and update Phase 2 progress.

### Next steps

Phase 2 is complete. Version 0.2.0 has everything it requires. The optional [trial of a small local model](model-trial.md) was finished afterwards.

### Exit criteria

All met on 27 December 2026. The [conversations](scenarios.md) are the evidence.

- MAVIS safely completes at least 20 documented text-command scenarios against simulated devices.
- Every state-changing action has a recorded decision, approval state, result, and simulated target.
- Scenes are expanded before permission decisions: every constituent command must be authorised before any scene execution. A scene label cannot hide a higher-risk device action.
- The scenario suite covers success, refusal, cancellation, invalid input, and simulated-device failure paths.
- Ambiguous requests require clarification; invalid model proposals, unavailable models, and timeouts leave state unchanged.
- Simulation state can be reset and scenarios can be replayed deterministically.
- The assistant loop is tested with outbound networking disabled and a scripted provider. Help, memory-context access, and simulated local actions do not require cloud services. Missing local artifacts fail clearly rather than downloading silently.
- `development` passes all automated checks without microphones, speakers, local models, or smart-home hardware.

Document the 20 text scenarios independently of the test count: they must exercise the composed assistant loop, not merely direct capability calls. Optional local-model results are reported separately and do not replace deterministic safety checks.

---

## Phase 3 — MAVIS Mind

**Goal:** give MAVIS reliable, understandable personal context without relying on a physical deployment or a local LLM.

The [Phase 3 plan](phase-3-plan.md) explains the decisions behind this scope.

### Scope

- [x] Keep private data out of synced folders, and upgrade the database safely.
- [x] Create an editable memory model with an owner, a source, an end date and a date of correction. There is no confidence score, because only confirmed facts are saved.
- [x] Teach MAVIS by talking to it, for example "next time I say film night, dim the lamp to 20". It repeats the instruction back and saves it as an exact rule only after confirmation. This includes creating scenes, which are currently written in the code.
- [x] Suggest routines from habits found in the audit trail ([#20](https://github.com/natebassett/mavis/issues/20)). A habit is only ever a suggestion; nothing runs by itself until it is accepted.
- [x] Add reminders, once or repeating, that only ever say something.
- [x] Add a short, typed list of preferences.
- [x] Give the user visibility and control over stored personal information.
- [x] Optionally, define MAVIS's manner as version-controlled configuration.
- [x] Optionally, search local documents without giving their text to the model.

### Planned delivery streams

Each stream is one issue with its own tests and documentation, and is merged before any stream that depends on it.

| Order | Stream | Outcome | Needs | Priority | Status |
| ---: | --- | --- | --- | --- | --- |
| 1 | Keep private data out of synced folders ([#27](https://github.com/natebassett/mavis/issues/27)) | Database, backups and log leave the project folder, away from cloud sync. | - | Must | Complete |
| 2 | Upgrade the database without losing anything ([#28](https://github.com/natebassett/mavis/issues/28)) | Numbered, all-or-nothing upgrades with a checked backup. | 1 | Must | Complete |
| 3 | One place for whatever waits for a yes, and one gate for every save ([#29](https://github.com/natebassett/mavis/issues/29)) | One pending question, and one check of emergency stop and dry run for every save. | - | Must | Complete |
| 4 | Understand "turn it off" straight after an action ([#30](https://github.com/natebassett/mavis/issues/30)) | "Turn it off" means the device just changed. | 3 | Must | Complete |
| 5 | Record what chose each action: a phrase, a routine or the model ([#31](https://github.com/natebassett/mavis/issues/31)) | Each action says whether a phrase, a routine or the model chose it. | 2 | Must | Complete |
| 6 | Record whose each memory is and where it came from ([#32](https://github.com/natebassett/mavis/issues/32)) | Each memory has a person, a source and an optional end date. | 2 | Must | Complete |
| 7 | See, correct and forget memories by typing ([#33](https://github.com/natebassett/mavis/issues/33)) | List, correct and erase memories in conversation. | 3, 6 | Must | Complete |
| 8 | Save scenes in the database ([#34](https://github.com/natebassett/mavis/issues/34)) | Scenes that can be added while Mavis runs. | 2, 5 | Must | Complete |
| 9 | Teach a routine by typing ([#35](https://github.com/natebassett/mavis/issues/35)) | "Next time I say ..." saves an exact phrase and its steps. | 3, 8 | Must | Complete |
| 10 | Remind me once ([#36](https://github.com/natebassett/mavis/issues/36)) | One-off reminders, on time or marked late. | 2, 3 | Must | Complete |
| 11 | Suggest routines from habits ([#37](https://github.com/natebassett/mavis/issues/37)) | Offers a routine for changes often made together. | 5, 9 | Must | Complete |
| 12 | Turn what the model worked out into an instant phrase ([#38](https://github.com/natebassett/mavis/issues/38)) | Saves a message the model understood, so it is instant next time. | 5, 9 | Should | Complete |
| 13 | Remind me again and again ([#39](https://github.com/natebassett/mavis/issues/39)) | Daily, weekday and weekly reminders. | 10 | Should | Complete |
| 14 | Preferences that change what Mavis does ([#40](https://github.com/natebassett/mavis/issues/40)) | A fixed list of settings, changed by typing. | 2, 3 | Should | Complete |
| 15 | Tell the model which lights are on ([#41](https://github.com/natebassett/mavis/issues/41)) | Measured, and [did not help](model-trial.md#second-trial-before-releasing-030). An exact rule in Phase 4 replaces it. | - | Should | Left out |
| 16 | Keep Mavis's manner in one file ([#42](https://github.com/natebassett/mavis/issues/42)) | Greetings and help in one version-controlled file. | - | Could | Complete |
| 17 | Search my own documents ([#43](https://github.com/natebassett/mavis/issues/43)) | Finds passages in chosen text files. | 2, 3 | Could | Complete |
| 18 | Prove Phase 3 and release 0.3.0 ([#44](https://github.com/natebassett/mavis/issues/44)) | Conversations that prove every exit criterion. | Every Must | Must | Complete |

### Exit criteria

All met on 28 December 2026. The [progress log](progress-log.md#what-proves-it) says what proves each one.

- A 0.2.0 database is upgraded without loss, and a failed upgrade changes nothing.
- A user can inspect, correct, and remove stored information, including taught rules and noticed habits. Forgotten text is gone from every file MAVIS keeps.
- Taught rules survive a restart and a change of language model, and always mean the same steps.
- A taught rule passes the same permission and approval checks as any other request. Guests cannot create rules for the home, and the language model cannot start one.
- Emergency stop and dry run block every kind of save.
- Reminders appear on time or marked late, including after a restart and when the clocks change.
- Context is drawn from explicit, traceable records rather than opaque or silent assumptions.
- Every "must" scenario passes offline, with no language model.

---

## Phase 4 — MAVIS Interfaces

**Goal:** let a person speak to MAVIS as well as type, and prepare it for a real home, while everything can still be proved in simulation.

The [Phase 4 plan](phase-4-plan.md) explains the decisions behind this scope.

### Scope

- [ ] Share one conversation, one open question and one set of safety rules between text, voice, reminders and notifications.
- [ ] Extend the household model with the interfaces in it: their room, what they can do, and whether they are private.
- [ ] Model listening, muted and deafened, and a manual override that leaves one device alone.
- [ ] Test voice flows with a scripted microphone, listener and speaker.
- [ ] Recognise who is speaking from voiceprints. Treat an uncertain match as a guest.
- [ ] Protect voiceprints as sensitive data: made only with the person's permission, kept locally, and easy to delete.
- [ ] Build the boundary for a real home, which can be slow, out of reach or changed by someone else, with a simulated version of it.
- [ ] Optionally, connect a real microphone and local speech software, chosen by a trial.
- [ ] Optionally, give MAVIS its own voice. It should not sound clearly male or female; check this with several listeners. Save its settings so the voice stays the same on new hardware, and do not copy a real person's voice.
- [ ] Optionally, translate commands and states for Home Assistant, tested without one.

### Planned delivery streams

| Order | Stream | Outcome | Needs | Priority | Status |
| ---: | --- | --- | --- | --- | --- |
| 1 | One conversation that every interface shares ([#45](https://github.com/natebassett/mavis/issues/45)) | The keyboard, a voice and the reminder clock share one conversation and one set of rules. | - | Must | Planned |
| 2 | Know which interface is speaking, and keep private replies private ([#46](https://github.com/natebassett/mavis/issues/46)) | Private replies reach only a private screen. | 1 | Must | Planned |
| 3 | Mute, deafen, and a stop that never waits ([#47](https://github.com/natebassett/mavis/issues/47)) | Mavis can be made not to speak or not to listen, and a stop works at once. | 1, 2 | Must | Planned |
| 4 | Leave a device alone ([#48](https://github.com/natebassett/mavis/issues/48)) | Mavis keeps its hands off one device. | 3 | Must | Planned |
| 5 | Talk to Mavis, with a scripted voice ([#49](https://github.com/natebassett/mavis/issues/49)) | A whole spoken conversation, without a microphone. | 2, 3 | Must | Planned |
| 6 | A home that can be slow, missing or changed by someone else ([#50](https://github.com/natebassett/mavis/issues/50)) | Mavis never says "done" when it does not know. | 3, 4 | Must | Planned |
| 7 | Recognise who is speaking, with their permission ([#51](https://github.com/natebassett/mavis/issues/51)) | Personal replies, by consent, and a voice that can be forgotten. | 2, 5 | Must | Planned |
| 8 | Pop-up reminders that give nothing away ([#52](https://github.com/natebassett/mavis/issues/52)) | A reminder is noticed when the window is hidden. | 2 | Should | Planned |
| 9 | Trial speech software on an ordinary laptop ([#53](https://github.com/natebassett/mavis/issues/53)) | Speed, memory, heat and mistakes, measured before choosing. | 5, 7 | Should | Planned |
| 10 | A real microphone and speech, as an optional install ([#54](https://github.com/natebassett/mavis/issues/54)) | Hold a key, speak and hear the answer. | 9 | Should | Planned |
| 11 | Give Mavis its own voice ([#55](https://github.com/natebassett/mavis/issues/55)) | One voice that is neither clearly a man's nor a woman's. | 10 | Should | Planned |
| 12 | Speak Home Assistant's language ([#56](https://github.com/natebassett/mavis/issues/56)) | Mavis's commands as Home Assistant messages, and back. | 6 | Should | Planned |
| 13 | "The light" means the one in this room ([#57](https://github.com/natebassett/mavis/issues/57)) | "Turn on the light" works without naming the room. | 2, 5 | Could | Planned |
| 14 | Prove Phase 4 and release 0.4.0 ([#58](https://github.com/natebassett/mavis/issues/58)) | Conversations that prove every exit criterion. | Every Must | Must | Planned |

### Exit criteria

- The core behaves identically when using simulated interfaces or a future real adapter.
- No microphone, speaker, device, or cloud account is required to verify the phase.
- An answer only ever counts for the question that person was shown, whichever interface it came from.
- Emergency stop works while MAVIS is busy, and stays after a restart.
- Nothing private is spoken aloud or shown on a shared screen.
- A recognised voice alone never approves, teaches, erases or does anything of more than low risk.
- A deleted voiceprint is gone from every file MAVIS keeps.
- MAVIS never reports a change as done when the home has not confirmed it.

---

## Phase 5 — MAVIS Product

**Goal:** make the software operable, maintainable, and safe to release before it reaches a real home server.

### Scope

- [ ] Create a private local API and administrative dashboard.
- [ ] Add user roles, logins, secret handling, settings validation, and permission management. Each person then has a private screen and their own reminders.
- [ ] Add optional internet search: off until turned on, showing exactly what will be sent, with clear offline results and no cloud inference.
- [ ] Add health checks, structured audit logs, and diagnostics.
- [ ] Add data export, a way to clear the record of actions, and managed backup/restore procedures, building on the database upgrades from Phase 3.
- [ ] Add release packaging, configuration profiles, upgrade checks, and rollback procedures.
- [ ] Version prompts, capability configurations, and future model configurations.

### Exit criteria

- A new instance can be configured, validated, upgraded, backed up, and restored predictably.
- Significant actions, configuration changes, and failures are observable and diagnosable.

---

## Phase 6 — MAVIS Home

**Goal:** deploy MAVIS to always-on hardware and connect the tested software to the real world.

### Scope

- [ ] Provision the home server and secure its local network access.
- [ ] Deploy and tune a suitable local model through a supported runtime, building on any earlier local-model evaluation. No cloud inference is required.
- [ ] Connect approved microphones, speakers, and real device adapters.
- [ ] Connect to a real Home Assistant, and to Matter devices through it.
- [ ] Listen for MAVIS's name, with a clear sign that the microphone is on.
- [ ] Measure recognition with real voices, then decide whether a recognised voice may do more. High-risk actions always need more than a voice.
- [ ] Change devices on a timer or when something happens, with separate permission and safe recovery. Phase 3 reminders only ever say something.
- [ ] Tune latency, reliability, energy use, privacy controls, and recovery behaviour.
- [ ] Establish a staged update process with model/configuration evaluation and rollback.

### Exit criteria

- MAVIS runs reliably as an always-on, local-network service.
- Real-world actions follow the same permission and audit rules proven in simulation.

---

## Phase 7 — MAVIS Developer

**Goal:** add a capable coding assistant after suitable model hardware is available.

### Scope

- [ ] Connect a capable local model provider to the previously defined model interface.
- [ ] Add workspace-aware code retrieval and task sessions.
- [ ] Add permissioned tools for reading files, producing patches, running tests, and inspecting diffs.
- [ ] Add coding-task evaluations, regression checks, and model/configuration comparisons.
- [ ] Support versioned model prompts, retrieval settings, and optional fine-tuning adapters.
- [ ] Add an approval-first workflow for modifications, commands, and Git operations.

### Exit criteria

- MAVIS can complete a defined set of coding tasks in a repository, with all changes reviewable and reversible.
- Changes in model, prompt, tool, or adapter behaviour are evaluated before promotion.

---

## Long-term research and optional expansion

These are deliberately outside the critical path:

- Foundation-model training from scratch.
- Full autonomous task delegation.
- Mobile, smart-mirror, smart-glasses, and wearable experiences.
- Distributed local AI networking.
- Using a voice as proof of identity for high-risk actions. Recognising who is speaking is in Phase 4.

They may be promoted into a future phase only after the preceding system is stable and the required hardware, privacy model, and safety controls are understood.

## Scope review process

At the end of each phase:

1. Confirm the exit criteria with real evidence.
2. Record deferred work rather than quietly adding it to the next milestone.
3. Reassess priorities, available hardware, and privacy/safety requirements.
4. Update this roadmap before beginning the next phase.

This keeps MAVIS ambitious without turning it into an unbounded project.
