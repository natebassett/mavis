"""Broken devices, repairs and starting again."""

import pytest

from mavis.capabilities import CapabilityRequest, CapabilityStatus
from mavis.home import HomeCapability, HomeSimulator, UnknownDeviceError


@pytest.fixture
def simulator():
    return HomeSimulator.with_default_fixture()


@pytest.fixture
def ask(simulator):
    home = HomeCapability(simulator)
    return lambda action, **parameters: home.execute(CapabilityRequest("home", action, parameters))


@pytest.mark.parametrize(
    ("broken", "action", "parameters"),
    [
        ("living-room-lamp", "set-power", {"device_id": "living-room-lamp", "power": True}),
        ("living-room-lamp", "read-state", {"device_id": "living-room-lamp"}),
        # The kitchen light comes last, after two steps that would have changed the lamp.
        ("kitchen-main-light", "apply-scene", {"scene_id": "movie-time"}),
    ],
)
def test_a_broken_device_fails_clearly_and_changes_nothing(
    simulator, ask, broken, action, parameters
):
    before = simulator.snapshot()
    simulator.break_device(broken)

    result = ask(action, **parameters)

    assert (result.status, result.error_code) == (CapabilityStatus.FAILED, "device_unavailable")
    assert result.message.endswith("is not responding. Nothing was changed.")
    assert simulator.snapshot() == before

    simulator.repair_device(broken)
    assert ask(action, **parameters).was_successful


def test_other_devices_keep_working(simulator, ask):
    simulator.break_device("living-room-lamp")

    assert ask("set-power", device_id="bedroom-light", power=True).was_successful


def test_a_preview_does_not_need_the_device_to_respond(simulator):
    simulator.break_device("living-room-lamp")
    request = CapabilityRequest(
        "home", "set-power", {"device_id": "living-room-lamp", "power": True}
    )

    assert HomeCapability(simulator).preview(request).refusal is None


def test_reset_returns_to_the_start_and_repairs_everything(simulator, ask):
    start = simulator.snapshot()
    ask("apply-scene", scene_id="movie-time")
    simulator.break_device("living-room-lamp")
    assert simulator.snapshot() != start

    simulator.reset()

    assert simulator.snapshot() == start
    assert ask("read-state", device_id="living-room-lamp").was_successful


def test_only_known_devices_can_be_broken_or_repaired(simulator):
    for change in (simulator.break_device, simulator.repair_device):
        with pytest.raises(UnknownDeviceError):
            change("garage-light")
