# Digital Home Contract

## Purpose

The digital-home domain model gives MAVIS one stable description of a household before any device integration exists. It is used first by the in-memory simulator and later by adapters for real smart-home systems.

The model is intentionally static. It describes a home's rooms, household members, device metadata, declared actions, and immutable state snapshots. It does not execute an action, decide permissions, or connect to hardware.

## Domain models

| Model | Responsibility |
| --- | --- |
| `Home` | Validated aggregate of rooms, household members, and devices. |
| `Room` | Named physical area with a stable room identifier. |
| `HouseholdMember` | Basic identity and role record, without credentials or voice data. |
| `Device` | Static metadata, room assignment, type, and declared supported actions. |
| `DeviceState` | Immutable, generic snapshot of one device's values. |
| `DeviceType` | Initial categories: light, switch, lock, and sensor. |
| `DeviceAction` | Initial declarations: read state, set power, set brightness, and set lock state. |
| `Scene` | Named, immutable, ordered collection of desired device changes. |

## Contract rules

- Identifiers are canonical lower-case strings using letters, numbers, underscores, or hyphens.
- A `Home` cannot contain duplicate room, member, or device identifiers.
- Every device must belong to a room that exists in its `Home`.
- Device state is separate from device metadata, so the later simulator owns changes without mutating the household definition.
- Models and top-level state mappings are immutable after creation.
- Roles are descriptive only in this section. The safety-policy feature will decide what roles may do.

## Example

```python
from app.home import Device, DeviceAction, DeviceType, Home, Room

kitchen = Room(room_id="kitchen", name="Kitchen")
kitchen_light = Device(
    device_id="kitchen-main-light",
    name="Kitchen Main Light",
    device_type=DeviceType.LIGHT,
    room_id="kitchen",
    supported_actions={
        DeviceAction.READ_STATE,
        DeviceAction.SET_POWER,
        DeviceAction.SET_BRIGHTNESS,
    },
)

home = Home(
    home_id="mavis-home",
    name="MAVIS Home",
    rooms=(kitchen,),
    devices=(kitchen_light,),
)
```

## Deterministic fixture baseline

`create_default_fixture()` returns a fresh fictional household for automated tests and future simulator development. It contains four rooms, two generic household records, and six devices:

| Device | Type | Initial state |
| --- | --- | --- |
| Kitchen Main Light | Light | Off, brightness `0` |
| Kitchen Coffee Switch | Switch | Off |
| Living Room Lamp | Light | Off, brightness `0` |
| Living Room Sensor | Sensor | `20.0` °C, no motion |
| Bedroom Light | Light | Off, brightness `0` |
| Entrance Door Lock | Lock | Simulated locked state |

The fixture is private, in-memory, and deterministic. It does not describe a real home, read sensors, retain test changes, or operate hardware. A `DigitalHomeFixture` requires an immutable baseline state for every declared device, which prevents incomplete test setup.

```python
from app.home import create_default_fixture

fixture = create_default_fixture()
state = fixture.state_for("living-room-sensor")
```

## In-memory simulator

`HomeSimulator` creates an isolated runtime state from a fixture. It supports device and room lookup, immutable snapshots, deterministic room-state queries, and validated device commands.

```python
from app.home import DeviceAction, DeviceCommand, HomeSimulator

simulator = HomeSimulator.with_default_fixture()
result = simulator.perform_action(
    DeviceCommand(
        "kitchen-main-light",
        DeviceAction.SET_POWER,
        {"power": True},
    )
)
```

Each state-changing action returns a `DeviceActionResult` containing a `StateTransition` with the previous snapshot, current snapshot, and sorted fields that actually changed. A `read-state` action returns the current state without creating a transition. Creating or changing a simulator never changes the fixture or another simulator instance.

The simulator routes every command through the device rules before changing its private state. Callers cannot use the public simulator API to bypass supported-action, parameter-type, or value-range validation. User permissions and confirmation requirements still belong to the later safety-policy section.

## Device commands and rules

`DeviceCommand` provides a typed, immutable instruction for one simulated device. `DeviceActionRules` validates the command against the device's declared actions and category before producing a canonical state patch.

Current parameter contracts are:

| Action | Valid device types | Parameters |
| --- | --- | --- |
| `read-state` | All declared devices | None |
| `set-power` | Light, switch | `power`: boolean |
| `set-brightness` | Light | `brightness`: integer from `0` to `100` |
| `set-lock-state` | Lock | `locked`: boolean |

Fixtures now validate every device declaration and initial state against these rules. Sensors remain read-only, every device must declare `read-state`, and state values must be simple scalar values that can later be logged or serialised predictably.

## Home capability adapter (2a.5)

`HomeCapability` exposes one supplied `HomeSimulator` through the standard capability framework. It is registered as `home` by the caller; it does not register itself or start a runtime.

```python
from app.capabilities import CapabilityRegistry, CapabilityRequest
from app.home import HomeCapability, HomeSimulator

simulator = HomeSimulator.with_default_fixture()
registry = CapabilityRegistry([HomeCapability(simulator)])

result = registry.execute(
    CapabilityRequest(
        capability="home",
        action="set-power",
        parameters={"device_id": "kitchen-main-light", "power": True},
    )
)

assert result.was_successful
assert result.data["simulated"] is True
assert result.data["state"]["power"] is True
```

### Request contract

All four device actions use the existing `DeviceAction` names. Every request requires a `device_id` in `parameters`, alongside exactly the action-specific parameters from the device-rules table above:

| Action | Complete request parameters |
| --- | --- |
| `read-state` | `device_id` |
| `set-power` | `device_id`, `power` |
| `set-brightness` | `device_id`, `brightness` |
| `set-lock-state` | `device_id`, `locked` |

The adapter copies the parameters, extracts `device_id`, constructs a `DeviceCommand`, and calls `HomeSimulator.perform_action()`. Device identifiers and action parameter keys use the command's existing normalisation rules. Unexpected parameters, duplicate normalised keys, invalid types, and out-of-range values are rejected by the same device rules as direct simulator calls. Request `context` is metadata; it does not supply parameters or grant permission.

### Result contract

Every result preserves the originating request's identifier, capability, and action. Successful results have these `data` fields:

| Field | Meaning |
| --- | --- |
| `simulated` | Always `True`; no physical device was operated. |
| `device_id` | Canonical identifier of the simulated target. |
| `state` | Copied current state values. |
| `changed` | Whether this action changed any state values. |
| `changed_fields` | Sorted tuple of the state keys that changed. |
| `previous_state` | Copied values before a state-changing action; `None` for a read. |

A read succeeds without a transition. Setting an existing value also succeeds, with `changed=False`, an empty `changed_fields` tuple, and equal previous/current state values. Result state mappings are independent copies: later actions or edits to the nested result values cannot change earlier simulator snapshots or runtime state. The standard capability contract freezes only the top-level `data` mapping. `json.dumps(dict(result.data))` serialises a successful result's payload without domain objects.

Expected failures are translated into terminal results:

| Condition | Status | Error code |
| --- | --- | --- |
| Action outside the adapter vocabulary | `unsupported` | `action_unsupported` |
| Device does not declare the requested action | `unsupported` | `unsupported_device_action` |
| Missing/malformed target or action parameters | `rejected` | `invalid_action_parameters` |
| Valid identifier for an unknown device | `rejected` | `unknown_device` |
| Valid identifier for an unknown scene | `rejected` | `unknown_scene` |
| Invalid scene definition or outcome | `rejected` | `invalid_scene` |
| Other typed simulator failure | `failed` | `home_simulation_failed` |
| Capability disabled in the registry | `rejected` | `capability_disabled` |

Invalid and unsupported commands leave simulator state unchanged. A disabled registry entry never calls the simulator. Programmer misuse (wrong constructor/request type or a request targeting another capability) raises `CapabilityContractError`; unexpected programming exceptions are not hidden as routine action failures.

### Execution boundary

This adapter operates only on fictional in-memory state. It does not interpret natural language, connect the orchestrator, evaluate user roles, request approval, or write an audit history. Those are later Phase 2 components. In particular, simulated lock actions demonstrate the device contract, not a completed permission or confirmation flow.

Run the focused adapter and registry checks with:

```powershell
python -m unittest tests.unit.test_home_capability tests.integration.test_home_capability_registry
```

## Simulated scenes (2a.6)

A scene groups several desired device changes into one named operation. It is not a routine, schedule, delay, or arbitrary script. `Scene(scene_id, name, commands)` normalises its identifier and name and copies its commands into an immutable tuple.

Scene definitions must:

- Contain at least one typed `DeviceCommand`, all state-changing rather than `read-state`.
- Have at most one command per `(device_id, action)` pair. Power and brightness may target the same light, but a scene cannot repeatedly toggle it.
- Target known devices with supported actions and valid parameters. `DigitalHomeFixture` validates these rules for every scene before accepting its catalog.
- Have unique scene identifiers within a fixture. Fixtures without scenes remain valid.

The default fixture includes two deterministic examples:

| Scene ID | Ordered desired changes |
| --- | --- |
| `movie-time` | Living Room Lamp on; its brightness `35`; Kitchen Main Light off. |
| `bedtime` | Kitchen Main Light off; Living Room Lamp off; Bedroom Light off; Kitchen Coffee Switch off; Entrance Door Lock locked. |

Power and brightness remain independent state fields. Turning a light off does not reset its brightness. Sensors are not changed by these scenes.

### Direct execution and atomicity

```python
from app.home import HomeSimulator

simulator = HomeSimulator.with_default_fixture()
scene = simulator.scene_for("movie-time")
result = simulator.perform_scene(scene)

assert result.changed
assert result.changed_device_ids == ("living-room-lamp",)
assert not simulator.perform_scene(scene).changed
```

`scene_for()` raises `UnknownSceneError` for an absent or malformed identifier. `perform_scene()` also accepts a directly constructed `Scene` and revalidates commands at execution time; it does not trust fixture-time validation alone.

Execution prepares each command against a private copy of runtime state, in scene order. A later command sees the staged changes from earlier commands, including changes to the same device. Only after every command, resulting state, and `SceneResult` passes validation is the complete staged state committed. Any preparation exception leaves all live device states unchanged; this includes a failure after an earlier command has successfully prepared.

`SceneResult` contains the original scene and an immutable tuple of `DeviceActionResult` values in exact command order. `changed` indicates any observable change, and `changed_device_ids` lists unique changed targets in the order of their first change. Each per-command result describes that step's before/after state, **not necessarily the device's final state after later steps**. Fixture baselines, other simulator instances, and earlier snapshots remain unchanged. Repeating a scene with all its desired values already present returns a no-op result.

This atomicity guarantee applies only to the synchronous in-memory simulator. Physical device operations cannot generally be rolled back as one transaction; a real adapter will need explicit partial-failure and recovery handling. Scenes here do not provide persistence, scheduling, concurrency control, or safety-policy decisions.

### Capability request and result

The `home` capability adds `apply-scene` alongside the four device actions:

```python
from app.capabilities import CapabilityRegistry, CapabilityRequest
from app.home import HomeCapability, HomeSimulator

registry = CapabilityRegistry([HomeCapability(HomeSimulator.with_default_fixture())])
result = registry.execute(
    CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})
)

assert result.was_successful
assert result.data["scene_id"] == "movie-time"
```

The request requires exactly `{"scene_id": <identifier>}`. The value is normalised; the parameter key is exact, as with `device_id`. Missing, malformed, or extra parameters produce `invalid_action_parameters`. The adapter looks up the fixture scene, so callers cannot inject commands or override its targets. Context neither supplies parameters nor grants authority. A disabled `home` capability never invokes scene execution.

Successful scene payloads contain `simulated=True`, canonical `scene_id`, aggregate `changed`, `changed_device_ids`, and an ordered `results` tuple. Each item has `action` plus all the device-result fields documented above. Payloads contain copied JSON-friendly values; editing nested result mappings cannot affect simulator state or another step's snapshots. Correlation, expected failure translation, and propagation of unexpected programming errors follow the existing capability contract. A no-op scene is a success, not a rejection.

Future action-lifecycle and safety-policy work must inspect and authorise **every expanded scene command before any execution**. A scene name alone must not hide a lock action or bypass approval requirements.

Run the scene checks with:

```powershell
python -m unittest tests.unit.test_home_scenes tests.integration.test_home_scene_capability tests.acceptance.test_home_scene_scenario
```

## Next sections

The remaining digital-home sections (2a.7 and 2a.8) will complete the broader integration and acceptance scenarios, then consolidate the simulation documentation and progress record. They will use the existing models, fixture baseline, simulator, capability adapter, and scenes rather than redefining rooms or devices.

Real integrations are explicitly out of scope for this feature. A future Home Assistant or Matter adapter must translate real devices into these same domain concepts rather than alter MAVIS core logic.
