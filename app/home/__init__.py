"""Domain contracts for MAVIS's simulated and future physical home."""

from app.home.errors import (
    DigitalHomeError,
    HomeSimulationError,
    InvalidHomeModelError,
    InvalidStateChangeError,
    UnknownDeviceError,
    UnknownRoomError,
)
from app.home.fixtures import DigitalHomeFixture, create_default_fixture
from app.home.models import (
    Device,
    DeviceAction,
    DeviceState,
    DeviceType,
    Home,
    HouseholdMember,
    HouseholdRole,
    Room,
)
from app.home.simulator import HomeSimulator, StateTransition

__all__ = [
    "Device",
    "DeviceAction",
    "DeviceState",
    "DeviceType",
    "DigitalHomeFixture",
    "DigitalHomeError",
    "Home",
    "HomeSimulationError",
    "HomeSimulator",
    "HouseholdMember",
    "HouseholdRole",
    "InvalidHomeModelError",
    "InvalidStateChangeError",
    "Room",
    "StateTransition",
    "UnknownDeviceError",
    "UnknownRoomError",
    "create_default_fixture",
]
