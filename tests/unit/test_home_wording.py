"""Plain-English messages from the simulated home."""

import pytest

from mavis.capabilities import CapabilityRequest
from mavis.home import HomeCapability, HomeSimulator


@pytest.fixture
def say():
    home = HomeCapability(HomeSimulator.with_default_fixture())
    return lambda action, **parameters: (
        home.execute(CapabilityRequest("home", action, parameters)).message
    )


def test_messages_describe_what_really_happened(say):
    lamp, lock = "living-room-lamp", "entrance-door-lock"

    assert say("set-brightness", device_id=lamp, brightness=40) == (
        "Set the Living Room Lamp to 40% brightness. It is switched off at the moment."
    )
    assert say("set-power", device_id=lamp, power=True) == "Turned on the Living Room Lamp."
    assert say("set-power", device_id=lamp, power=True) == "The Living Room Lamp is already on."
    assert say("read-state", device_id=lamp) == "The Living Room Lamp is on, at 40% brightness."
    assert say("set-lock-state", device_id=lock, locked=False) == "Unlocked the Entrance Door Lock."
    assert say("read-state", device_id=lock) == "The Entrance Door Lock is unlocked."
    assert say("read-state", device_id="living-room-sensor") == (
        "The Living Room Sensor reads 20 °C, no motion."
    )
    assert say("apply-scene", scene_id="movie-time") == (
        "Movie Time is set. Changed: Living Room Lamp."
    )
    assert say("apply-scene", scene_id="movie-time") == "Movie Time is already set."
