"""Saved scenes run only while the home is as it was when they were saved."""

from dataclasses import replace

import pytest

from mavis.capabilities import CapabilityRegistry, CapabilityRequest, RiskLevel, Source
from mavis.database import Database
from mavis.home import (
    DeviceActionRules,
    DeviceCommand,
    DeviceState,
    DeviceType,
    DigitalHomeError,
    HomeCapability,
    HomeSimulator,
    create_default_fixture,
)
from mavis.routines import RoutineStore

LAMP_ON = DeviceCommand("living-room-lamp", "set-power", {"power": True})
LAMP_30 = DeviceCommand("living-room-lamp", "set-brightness", {"brightness": 30})
LOCK = DeviceCommand("entrance-door-lock", "set-lock-state", {"locked": True})
TEACH_AGAIN = "Please teach it to me again."


class SavedScenes:
    """A database of routines, and a home that can be swapped for a slightly different one."""

    def __init__(self, folder):
        self.database = Database(folder / "mavis.sqlite3")
        self.use(create_default_fixture())

    def use(self, fixture):
        """Start again with this home and the same database."""
        self.home = HomeSimulator(fixture)
        self.store = RoutineStore(self.database, fixture.home)
        self.registry = CapabilityRegistry([HomeCapability(self.home, self.store.scene_for)])

    def save(self, *commands, phrase="film night"):
        """Save a routine and return the ID to start it with."""
        self.store.save(phrase, commands, "mavis-owner")
        return self.store.find(phrase).scene_id

    def run(self, scene_id, source=Source.ROUTINE):
        """Ask the home for a scene."""
        parameters = {"scene_id": scene_id}
        return self.registry.execute(
            CapabilityRequest("home", "apply-scene", parameters, source=source)
        )

    def damage(self, steps):
        """Replace the saved steps of every routine."""
        with self.database.connect() as connection:
            connection.execute("UPDATE routines SET steps = ?", (steps,))


@pytest.fixture
def scenes(tmp_path):
    return SavedScenes(tmp_path)


def altered(**changes):
    """Return the usual home with a different living room lamp, or without one."""
    fixture = create_default_fixture()
    lamp = fixture.home.device_by_id("living-room-lamp")
    devices = [device for device in fixture.home.devices if device != lamp]
    states = dict(fixture.initial_states)
    if not changes:
        del states[lamp.device_id]
    else:
        devices.append(replace(lamp, **changes))
        if "device_type" in changes:
            states[lamp.device_id] = DeviceState(lamp.device_id, {"power": False})
    home = replace(fixture.home, devices=tuple(devices))
    return replace(fixture, home=home, initial_states=states, scenes=())


def test_a_saved_scene_runs_after_a_restart(scenes):
    scene_id = scenes.save(LAMP_ON, LAMP_30)
    scenes.use(create_default_fixture())

    result = scenes.run(scene_id)

    assert result.was_successful
    assert result.message == "That routine is set. Changed: Living Room Lamp."
    assert scenes.home.state_for("living-room-lamp").values == {"power": True, "brightness": 30}


@pytest.mark.parametrize("source", [Source.MODEL, Source.PHRASE, Source.UNKNOWN])
def test_only_mavis_s_own_code_can_start_a_saved_scene(scenes, source):
    scene_id = scenes.save(LAMP_ON)
    before = scenes.home.snapshot()

    assert scenes.run(scene_id, source).error_code == "unknown_scene"
    assert scenes.home.snapshot() == before


@pytest.mark.parametrize(
    "fixture",
    [
        altered(),
        altered(name="Living Room Heater"),
        altered(
            device_type=DeviceType.SWITCH,
            supported_actions=("read-state", "set-power"),
        ),
    ],
    ids=["missing", "renamed", "other type"],
)
def test_nothing_runs_if_one_device_is_different(scenes, fixture):
    scene_id = scenes.save(LOCK, LAMP_ON)
    scenes.use(fixture)
    before = scenes.home.snapshot()

    result = scenes.run(scene_id)

    assert result.error_code == "invalid_scene"
    assert result.message.endswith(TEACH_AGAIN)
    assert scenes.home.snapshot() == before


def test_nothing_runs_if_a_step_became_riskier(scenes, monkeypatch):
    scene_id = scenes.save(LAMP_ON)
    monkeypatch.setattr(
        DeviceActionRules, "risk_of", staticmethod(lambda device, command: RiskLevel.MEDIUM)
    )

    assert scenes.run(scene_id).message.endswith(TEACH_AGAIN)


@pytest.mark.parametrize("steps", ["", "null", "[]", "[1]", "{}", '[{"device_id": 3}]', "[{}]"])
def test_a_damaged_row_is_listed_but_does_nothing(scenes, steps):
    scene_id = scenes.save(LAMP_ON)
    scenes.damage(steps)
    scenes.save(LOCK, phrase="night night")

    damaged, healthy = scenes.store.all()

    assert (damaged.phrase, damaged.commands) == ("film night", ())
    assert healthy.commands == (LOCK,)
    assert scenes.run(scene_id).message.endswith(TEACH_AGAIN)


@pytest.mark.parametrize(
    ("commands", "reason"),
    [
        ([], "A routine can have one to 5 steps."),
        ([LAMP_ON] * 6, "A routine can have one to 5 steps."),
        ([LAMP_ON, LAMP_ON], "A scene must not repeat an action for the same device."),
        ([replace(LOCK, parameters={"locked": False})], "I cannot put unlocking in a routine"),
        ([replace(LAMP_30, parameters={"brightness": 101})], "Brightness must be a whole number"),
        ([replace(LAMP_ON, device_id="attic-fan")], "Unknown device"),
        ([replace(LOCK, action="set-power", parameters={"power": True})], "The Entrance Door"),
        ([replace(LAMP_ON, action="read-state", parameters={})], "Scene commands must change"),
    ],
)
def test_what_may_not_be_saved(scenes, commands, reason):
    with pytest.raises(DigitalHomeError, match=reason):
        scenes.store.save("film night", commands, "mavis-owner")

    assert scenes.store.all() == ()


def test_teaching_a_phrase_again_replaces_it_under_a_new_id(scenes):
    old = scenes.save(LAMP_ON)
    first = scenes.store.find("film night")

    new = scenes.save(LAMP_30)

    assert [routine.commands for routine in scenes.store.all()] == [(LAMP_30,)]
    assert old != new
    assert scenes.run(old).message == "I no longer have that routine, so nothing was changed."
    assert scenes.store.remove(first) is False
    assert scenes.store.remove(scenes.store.find("film night")) is True
    assert scenes.store.all() == ()
