"""Domain contracts for MAVIS's simulated and future physical home."""

from app.home.capability import HomeCapability
from app.home.errors import (
    DeviceActionValidationError,
    DigitalHomeError,
    HomeSimulationError,
    InvalidActionParametersError,
    InvalidDeviceDefinitionError,
    InvalidDeviceStateError,
    InvalidHomeModelError,
    InvalidStateChangeError,
    UnknownDeviceError,
    UnknownRoomError,
    UnsupportedDeviceActionError,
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
from app.home.simulator import DeviceActionResult, HomeSimulator, StateTransition
from app.home.rules import DeviceActionRules, DeviceCommand

__all__ = [
    "Device",
    "DeviceAction",
    "DeviceActionRules",
    "DeviceActionResult",
    "DeviceActionValidationError",
    "DeviceCommand",
    "DeviceState",
    "DeviceType",
    "DigitalHomeFixture",
    "DigitalHomeError",
    "Home",
    "HomeCapability",
    "HomeSimulationError",
    "HomeSimulator",
    "HouseholdMember",
    "HouseholdRole",
    "InvalidHomeModelError",
    "InvalidActionParametersError",
    "InvalidDeviceDefinitionError",
    "InvalidDeviceStateError",
    "InvalidStateChangeError",
    "Room",
    "StateTransition",
    "UnknownDeviceError",
    "UnknownRoomError",
    "UnsupportedDeviceActionError",
    "create_default_fixture",
]
