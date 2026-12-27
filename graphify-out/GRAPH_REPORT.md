# Graph Report - mavis  (2026-11-09)

## Corpus Check
- Corpus is ~17,386 words - fits in a single context window. You may not need a graph.

## Summary
- 601 nodes · 1588 edges · 34 communities (14 shown, 20 thin omitted)
- Extraction: 86% EXTRACTED · 14% INFERRED · 0% AMBIGUOUS · INFERRED: 225 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Home Simulator Core
- Capability Framework Docs
- Database Layer
- Config & Agent Services
- Home Capability & Errors
- Home Models & Fixtures
- Capability Registry
- Capability Base & Errors
- Device Rules & State
- Capability Request Tests
- HomeCapability Adapter
- Capability Results
- CI Workflow
- Capability Contracts
- Default Fixture
- Capability Status & Scenarios
- Registry Execution Tests
- Rooms & Model Tests
- Test Runner
- Registry Integration Tests
- Scenes
- Framework Unit Tests
- State Transitions
- Intent Router
- Device & Role Enums
- Contract Scenario Tests

## God Nodes (most connected - your core abstractions)
1. `CapabilityRequest` - 67 edges
2. `DeviceCommand` - 48 edges
3. `HomeSimulator` - 46 edges
4. `CapabilityRegistry` - 38 edges
5. `InvalidHomeModelError` - 34 edges
6. `DeviceState` - 32 edges
7. `HomeCapability` - 30 edges
8. `create_default_fixture()` - 30 edges
9. `DeviceActionRules` - 29 edges
10. `Scene` - 29 edges

## Surprising Connections (you probably didn't know these)
- `Phase 2 exit criteria (20 text scenarios, scene expansion before permission)` --semantically_similar_to--> `Given/When/Then scenario convention`  [INFERRED] [semantically similar]
  ROADMAP.md → tests/README.md
- `fail_later()` --calls--> `HomeSimulationError`  [EXTRACTED]
  tests/unit/test_home_scenes.py → app/home/errors.py
- `Capability framework non-goals (no policy engine, approval UI, audit store)` --conceptually_related_to--> `Safety policy (risk, confirmation, dry-run, emergency stop)`  [INFERRED]
  docs/capability-framework.md → ROADMAP.md
- `Digital home section log 2a.1-2a.8` --references--> `Digital home contract`  [INFERRED]
  ROADMAP.md → docs/digital-home.md
- `EchoCapability` --inherits--> `Capability`  [EXTRACTED]
  tests/support/capabilities.py → app/capabilities/base.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Assistant loop composition** — roadmap_assistant_loop, roadmap_safety_policy, roadmap_audit_events, roadmap_simulation_tools, roadmap_model_provider, roadmap_memory_contract [EXTRACTED 1.00]
- **Capability framework core contracts** — docs_capability_framework_capability, docs_capability_framework_request, docs_capability_framework_result, docs_capability_framework_registry [INFERRED 0.85]
- **Digital home simulation stack** — docs_digital_home_domain_models, docs_digital_home_fixture, docs_digital_home_simulator, docs_digital_home_device_rules, docs_digital_home_scene, docs_digital_home_home_capability [INFERRED 0.85]

## Communities (34 total, 20 thin omitted)

### Community 0 - "Home Simulator Core"
Cohesion: 0.06
Nodes (9): DeviceCommand, Scene, HomeSimulator, DeviceActionRulesTests, lamp_power(), SceneDefinitionTests, SceneSimulatorTests, fail_later() (+1 more)

### Community 1 - "Capability Framework Docs"
Cohesion: 0.06
Nodes (52): Capability (abstract adapter), CapabilityConfiguration, Capability contract rules (immutability, UTC, correlation), Capability framework, Capability framework non-goals (no policy engine, approval UI, audit store), CapabilityRegistry, CapabilityRequest, CapabilityResult (+44 more)

### Community 2 - "Database Layer"
Cohesion: 0.10
Nodes (3): Database, MemoryManager, SemanticSearch

### Community 3 - "Config & Agent Services"
Cohesion: 0.10
Nodes (7): ConfigManager, AgentMessage, BackgroundService, MessageBus, Orchestrator, setup_logger(), main()

### Community 4 - "Home Capability & Errors"
Cohesion: 0.12
Nodes (11): DeviceActionValidationError, DigitalHomeError, HomeSimulationError, InvalidActionParametersError, InvalidDeviceDefinitionError, UnknownDeviceError, UnknownRoomError, UnknownSceneError (+3 more)

### Community 5 - "Home Models & Fixtures"
Cohesion: 0.14
Nodes (8): InvalidHomeModelError, _as_tuple(), _ensure_unique_identifiers(), _freeze_mapping(), Home, HouseholdMember, _normalise_identifier(), _normalise_name()

### Community 6 - "Capability Registry"
Cohesion: 0.14
Nodes (4): Capability, CapabilityConfiguration, CapabilityRegistry, EchoCapability

### Community 7 - "Capability Base & Errors"
Cohesion: 0.14
Nodes (5): CapabilityContractError, CapabilityError, CapabilityExecutionError, CapabilityNotFoundError, CapabilityRegistrationError

### Community 8 - "Device Rules & State"
Cohesion: 0.17
Nodes (4): InvalidDeviceStateError, Device, DeviceState, DeviceActionRules

### Community 10 - "HomeCapability Adapter"
Cohesion: 0.14
Nodes (4): HomeCapability, HomeSceneScenarioTests, HomeCapabilityRegistryIntegrationTests, HomeSimulatorActionIntegrationTests

### Community 12 - "CI Workflow"
Cohesion: 0.11
Nodes (17): name, runs-on, steps, timeout-minutes, jobs, automated-tests, name, on (+9 more)

### Community 13 - "Capability Contracts"
Cohesion: 0.23
Nodes (4): _freeze_mapping(), _normalise_identifier(), _normalise_timestamp(), InvalidCapabilityRequestError

### Community 14 - "Default Fixture"
Cohesion: 0.18
Nodes (3): create_default_fixture(), DigitalHomeFixture, DigitalHomeFixtureTests

### Community 18 - "Test Runner"
Cohesion: 0.21
Nodes (3): build_suite(), main(), parse_arguments()

## Knowledge Gaps
- **11 isolated node(s):** `Product direction (offline core, local control, safe by design, modular, software-first)`, `Keyword intent router`, `In-process message bus`, `Phase-based feature-branch workflow and quality gate`, `Phase 3 MAVIS Mind` (+6 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 199 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `CapabilityRequest` connect `Capability Request Tests` to `Home Capability & Errors`, `Capability Registry`, `Capability Base & Errors`, `HomeCapability Adapter`, `Capability Results`, `Capability Contracts`, `Capability Status & Scenarios`, `Registry Execution Tests`, `Registry Integration Tests`, `Framework Unit Tests`, `Contract Scenario Tests`?**
  _High betweenness centrality (0.108) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `CapabilityRequest` (e.g. with `Capability` and `InvalidCapabilityRequestError`) actually correct?**
  _`CapabilityRequest` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Product direction (offline core, local control, safe by design, modular, software-first)`, `Keyword intent router`, `In-process message bus` to the rest of the system?**
  _11 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Home Simulator Core` be split into smaller, more focused modules?**
  _Cohesion score 0.056790123456790124 - nodes in this community are weakly interconnected._
- **Why does `HomeSimulator` connect `Home Simulator Core` to `Home Capability & Errors`, `Home Models & Fixtures`, `Device Rules & State`, `HomeCapability Adapter`, `Default Fixture`, `Capability Status & Scenarios`, `Rooms & Model Tests`, `Scenes`, `State Transitions`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `DeviceCommand` (e.g. with `HomeCapability` and `DeviceActionValidationError`) actually correct?**
  _`DeviceCommand` has 8 INFERRED edges - model-reasoned connections that need verification._
- **Should `Capability Framework Docs` be split into smaller, more focused modules?**
  _Cohesion score 0.06313497822931785 - nodes in this community are weakly interconnected._