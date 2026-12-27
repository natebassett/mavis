"""Acceptance scenarios for simulated home control."""

from __future__ import annotations

import pytest

from mavis.capabilities import (
    CapabilityConfiguration,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityStatus,
)
from mavis.home import HomeCapability, HomeSimulator


@pytest.fixture
def home():
    simulator = HomeSimulator.with_default_fixture()
    return CapabilityRegistry([HomeCapability(simulator)]), simulator


def execute(registry, action, device_id, **parameters):
    return registry.execute(
        CapabilityRequest("home", action, {"device_id": device_id, **parameters})
    )


def test_light_power_and_brightness_change_only_the_selected_light(home):
    registry, simulator = home
    before = simulator.snapshot()

    powered = execute(registry, "set-power", "living-room-lamp", power=True)
    brightness = execute(registry, "set-brightness", "living-room-lamp", brightness=40)
    read = execute(registry, "read-state", "living-room-lamp")
    assert powered.status is CapabilityStatus.SUCCEEDED
    assert brightness.status is CapabilityStatus.SUCCEEDED
    assert read.status is CapabilityStatus.SUCCEEDED
    assert read.data["state"] == {"power": True, "brightness": 40}
    assert simulator.state_for("living-room-lamp").values == {"power": True, "brightness": 40}
    for device_id, state in before.items():
        if device_id != "living-room-lamp":
            assert simulator.state_for(device_id) == state


def test_sensor_read_returns_temperature_and_motion_without_changes(home):
    registry, simulator = home
    before = simulator.snapshot()
    result = registry.execute(
        CapabilityRequest("home", "read-state", {"device_id": "living-room-sensor"})
    )

    assert result.status is CapabilityStatus.SUCCEEDED
    assert result.data["state"] == {"temperature-celsius": 20.0, "motion-detected": False}
    assert simulator.snapshot() == before


def test_entrance_door_unlock_then_lock_reports_each_transition(home):
    registry, simulator = home
    unlocked = execute(registry, "set-lock-state", "entrance-door-lock", locked=False)
    locked = execute(registry, "set-lock-state", "entrance-door-lock", locked=True)

    assert unlocked.status is CapabilityStatus.SUCCEEDED
    assert unlocked.data["previous_state"] == {"locked": True}
    assert unlocked.data["state"] == {"locked": False}
    assert locked.status is CapabilityStatus.SUCCEEDED
    assert locked.data["previous_state"] == {"locked": False}
    assert locked.data["state"] == {"locked": True}
    assert simulator.state_for("entrance-door-lock").values == {"locked": True}


def test_sensor_power_request_is_unsupported_without_changes(home):
    registry, simulator = home
    before = simulator.snapshot()
    result = execute(registry, "set-power", "living-room-sensor", power=True)

    assert result.status is CapabilityStatus.UNSUPPORTED
    assert result.error_code == "unsupported_device_action"
    assert result.data == {}
    assert simulator.snapshot() == before


def test_unknown_device_is_rejected_without_changes(home):
    registry, simulator = home
    before = simulator.snapshot()
    result = execute(registry, "set-power", "unknown-device", power=True)

    assert result.status is CapabilityStatus.REJECTED
    assert result.error_code == "unknown_device"
    assert result.data == {}
    assert simulator.snapshot() == before


def test_disabled_home_rejects_then_reenabled_home_accepts_request(home):
    registry, simulator = home
    request = CapabilityRequest(
        "home", "set-power", {"device_id": "living-room-lamp", "power": True}
    )
    before = simulator.snapshot()
    registry.configure(CapabilityConfiguration("home", enabled=False))
    disabled = registry.execute(request)
    assert disabled.status is CapabilityStatus.REJECTED
    assert disabled.error_code == "capability_disabled"
    assert disabled.data == {}
    assert simulator.snapshot() == before

    registry.configure(CapabilityConfiguration("home", enabled=True))
    enabled = registry.execute(request)
    assert enabled.status is CapabilityStatus.SUCCEEDED
    assert enabled.data["state"] == {"power": True, "brightness": 0}
