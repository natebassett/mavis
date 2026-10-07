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

## Delivery model

MAVIS uses a phase-based feature-branch workflow. It keeps the stable product line protected while allowing the active phase to evolve through small, reviewable changes.

```text
main                         Stable, release-ready history
└── p2/sandbox               Active Phase 2 integration branch
    └── p2/<feature>         Focused, short-lived feature branch
```

The same convention applies to later phases, for example `p3/<feature>` and `p4/<feature>`.

### Branch responsibilities

| Branch | Responsibility |
| --- | --- |
| `main` | Contains only validated, release-ready milestones. Each completed phase is merged here. |
| `p<phase>/<integration>` | Integrates tested features for one active phase; currently `p2/sandbox`. |
| `p<phase>/<feature>` | Contains one coherent, independently reviewable outcome and its tests. |

### Feature quality gate

Before a feature branch merges into its phase integration branch, it must:

1. Have a narrow written purpose and avoid unrelated changes.
2. Include automated tests or documented validation appropriate to the feature.
3. Update relevant documentation, configuration examples, or migration notes.
4. Pass the phase integration checks.
5. Be reviewed through a pull request, including self-review when MAVIS is a solo project.

Feature branches are created from the current phase integration branch and merged back promptly. Avoid opening dependent branches at the same time; begin the next one after its prerequisite has reached the integration branch.

---

## Phase 1 — MAVIS Kernel

**Goal:** establish the dependable software foundation of MAVIS.

### Current scope

- [x] Repository setup, `.gitignore`, and environment configuration.
- [x] Application logging and configuration manager.
- [x] Console background runtime.
- [x] Orchestrator shell.
- [x] Intent types, routing, confidence, and unknown-intent fallback.
- [x] SQLite memory database and preference storage.
- [x] Semantic embeddings and semantic memory search.
- [x] Agent-message type and in-process message bus.

### Exit criteria

- The foundation is documented, repeatable to set up, and protected from sensitive-data commits.
- Core modules have clear responsibilities and do not depend on future hardware.

---

## Phase 2 — MAVIS Sandbox

**Goal:** make MAVIS a safe, demonstrable assistant in a completely simulated environment.

### Scope

- [x] Define capability interfaces for action execution, device state, and structured execution results. The model-response contract is a separate unfinished stream below.
- [x] Implement a capability registry, shared error types, and configuration validation.
- [ ] Implement a simulated household: rooms, users, lights, locks, scenes, and routine device states.
- [ ] Add an action lifecycle: plan, validate, request approval, execute, and record a result.
- [ ] Add risk classification, permission rules, confirmation flows, dry-run mode, and an emergency stop.
- [ ] Add a timestamped audit/event trail with human-readable explanations and correlation identifiers.
- [ ] Add resettable simulation state, deterministic time, scenario fixtures, and simulated failure modes.
- [ ] Define a `ModelProvider` boundary with a fake scripted implementation for deterministic development and CI. A real local runtime is optional only after the safe assistant loop is complete.
- [ ] Define the memory-context boundary needed by actions; richer personal memory remains Phase 3 work.
- [ ] Build an end-to-end assistant loop connecting conversation, intent/model proposals, memory context, clarification, permission decisions, simulated capabilities, and result explanations.
- [x] Create a formal automated unit, integration, and acceptance test suite.
- [x] Add continuous integration for deterministic automated tests.
- [ ] Extend the existing console input loop with useful help, status, pending-approval, cancellation, and diagnostic output.
- [ ] Optionally evaluate a lightweight local model on existing hardware; keep this outside the required Phase 2 exit gate.

### Planned delivery streams

Phase 2 is intentionally split into focused feature branches. Each stream includes its own tests and documentation, then merges into `p2/sandbox` before the next dependent stream begins.

| Order | Feature branch | Outcome | Depends on | Status |
| ---: | --- | --- | --- | --- |
| 1 | `p2/capability-framework` | Stable contracts for capabilities, requests, results, errors, and registration. | MAVIS Kernel | Complete |
| 2 | `p2/test-harness` | Test layout, fixtures, scenario conventions, integration checks, and CI. | MAVIS Kernel | Complete |
| 3 | `p2/digital-home` | Simulated rooms, users, devices, scenes, and deterministic state changes. | Capability framework, test harness | In progress |
| 4 | `p2/action-lifecycle` | Structured planning, validation, execution, and result handling. | Capability framework, digital home | Planned |
| 5 | `p2/safety-policy` | Risk levels, confirmations, permissions, dry-run, and emergency-stop rules. | Action lifecycle | Planned |
| 6 | `p2/audit-events` | Inspectable event history, explanations, and action correlation. | Action lifecycle, safety policy | Planned |
| 7 | `p2/simulation-tools` | State reset, deterministic clock, fixtures, and fault injection. | Digital home, test harness | Planned |
| 8 | `p2/model-provider-contract` | Replaceable model interface and a fake scripted provider for tests. | Capability framework | Planned |
| 9 | `p2/memory-contract` | Explicit action-to-memory context and storage boundary. | Capability framework | Planned |
| 10 | `p2/assistant-loop` | Conversation-to-action composition: clarify ambiguous requests, handle approvals/cancellation, execute validated proposals, and explain actual results. | Safety policy, audit events, simulation tools, model-provider contract, memory contract | Planned |
| 11 | `p2/diagnostics` | Help/health/status output, pending-action inspection, configuration checks, and developer diagnostics. | Assistant loop, audit events | Planned |
| 12 | `p2/local-model-pilot` | Optional lightweight local-provider evaluation: paraphrases, clarification, invalid proposals, latency, and offline behaviour. | Assistant loop, diagnostics | Optional; not an exit requirement |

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
- [ ] **2a.7** — Complete digital-home integration and acceptance scenarios.
- [ ] **2a.8** — Document the completed simulation contract and update Phase 2 progress.

### Phase 2 trajectory review — 2026-10-07

The software-first trajectory remains appropriate. Digital home sections 2a.1–2a.6 are implemented, including named scenes that commit simulated state only after every step succeeds. The automated suite currently passes 90 tests. This is evidence for the current contracts and simulator, not completion of the whole sandbox or of language understanding.

Next, finish 2a.7's broader digital-home integration/acceptance scenarios and 2a.8's consolidated documentation, then review and merge the feature through the existing branch quality gate. Continue with the action lifecycle, safety, and audit streams before adding model-driven execution. The roadmap now explicitly names the assistant-loop composition work and permits an earlier optional local-model trial without making hardware or model downloads a blocker.

### Exit criteria

- MAVIS safely completes at least 20 documented text-command scenarios against simulated devices.
- Every state-changing action has a recorded decision, approval state, result, and simulated target.
- Scenes are expanded before permission decisions: every constituent command must be authorised before any scene execution. A scene label cannot hide a higher-risk device action.
- The scenario suite covers success, refusal, cancellation, invalid input, and simulated-device failure paths.
- Ambiguous requests require clarification; invalid model proposals, unavailable models, and timeouts leave state unchanged.
- Simulation state can be reset and scenarios can be replayed deterministically.
- The assistant loop is tested with outbound networking disabled and a scripted provider. Help, memory-context access, and simulated local actions do not require cloud services. Missing local artifacts fail clearly rather than downloading silently.
- The phase integration branch passes all automated checks without microphones, speakers, local models, or smart-home hardware.

Document the 20 text scenarios independently of the test count: they must exercise the composed assistant loop, not merely direct capability calls. Optional local-model results are reported separately and do not replace deterministic safety checks.

---

## Phase 3 — MAVIS Mind

**Goal:** give MAVIS reliable, understandable personal context without relying on a physical deployment or a local LLM.

### Scope

- [ ] Create an editable memory model with source, confidence, retention, and correction history.
- [ ] Build explicit preference and routine data structures.
- [ ] Add reminders, schedules, and planning data structures.
- [ ] Add local document-ingestion and retrieval interfaces with test data.
- [ ] Define MAVIS's personality and response rules as version-controlled configuration.
- [ ] Give the user visibility and control over stored personal information.

### Exit criteria

- A user can inspect, correct, and remove stored information.
- Context is drawn from explicit, traceable records rather than opaque or silent assumptions.

---

## Phase 4 — MAVIS Interfaces

**Goal:** prepare MAVIS to interact with a person and a home while retaining fully simulated development paths.

### Scope

- [ ] Define adapters for text, voice input, speech output, displays, and notifications.
- [ ] Model listening, muted, deafened, and manual-override states.
- [ ] Extend the existing household model for interface identity and permission requirements rather than redefine rooms and devices.
- [ ] Build Home Assistant/Matter integration boundaries and simulated implementations.
- [ ] Add optional internet-search/page-reading interfaces, query privacy rules, and explicit offline/unavailable results, without a cloud-inference dependency.
- [ ] Test wake and voice flows with synthetic events and recorded fixtures only where consented.

### Exit criteria

- The core behaves identically when using simulated interfaces or a future real adapter.
- No microphone, speaker, device, or cloud account is required to verify the phase.

---

## Phase 5 — MAVIS Product

**Goal:** make the software operable, maintainable, and safe to release before it reaches a real home server.

### Scope

- [ ] Create a private local API and administrative dashboard.
- [ ] Add user roles, secret handling, settings validation, and permission management.
- [ ] Add scheduling, health checks, structured audit logs, and diagnostics.
- [ ] Add data migrations, export/delete controls, and backup/restore procedures.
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
- [ ] Integrate selected smart-home services and device protocols.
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
- Advanced multi-user voice authentication.

They may be promoted into a future phase only after the preceding system is stable and the required hardware, privacy model, and safety controls are understood.

## Scope review process

At the end of each phase:

1. Confirm the exit criteria with real evidence.
2. Record deferred work rather than quietly adding it to the next milestone.
3. Reassess priorities, available hardware, and privacy/safety requirements.
4. Update this roadmap before beginning the next phase.

This keeps MAVIS ambitious without turning it into an unbounded project.
