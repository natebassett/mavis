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

## Next sections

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

## Next sections

The next digital-home sections will add action validation, a capability adapter, and scenes. They will use this contract, fixture baseline, and simulator rather than redefining rooms or devices.

Real integrations are explicitly out of scope for this feature. A future Home Assistant or Matter adapter must translate real devices into these same domain concepts rather than alter MAVIS core logic.
