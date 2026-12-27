"""Domain contracts for MAVIS's simulated and future physical home."""

from mavis.home.capability import HomeCapability
from mavis.home.errors import (
    DeviceActionValidationError,
    DeviceUnavailableError,
    DigitalHomeError,
    HomeSimulationError,
    InvalidActionParametersError,
    InvalidDeviceDefinitionError,
    InvalidDeviceStateError,
    InvalidHomeModelError,
    InvalidSceneError,
    InvalidStateChangeError,
    UnknownDeviceError,
    UnknownHomeActionError,
    UnknownSceneError,
    UnsupportedDeviceActionError,
)
from mavis.home.fixtures import DigitalHomeFixture, create_default_fixture
from mavis.home.models import (
    Device,
    DeviceAction,
    DeviceState,
    DeviceType,
    Home,
    HouseholdMember,
    HouseholdRole,
    Room,
)
from mavis.home.rules import DeviceActionRules, DeviceCommand
from mavis.home.scenes import Scene
from mavis.home.simulator import (
    DeviceActionResult,
    HomeSimulator,
    SceneResult,
    StateTransition,
)
from mavis.home.wording import describe_command

__all__ = [
    "Device",
    "DeviceAction",
    "DeviceActionRules",
    "DeviceActionResult",
    "DeviceActionValidationError",
    "DeviceCommand",
    "DeviceState",
    "DeviceType",
    "DeviceUnavailableError",
    "DigitalHomeFixture",
    "DigitalHomeError",
    "Home",
    "HomeCapability",
    "HomeSimulationError",
    "HomeSimulator",
    "HouseholdMember",
    "HouseholdRole",
    "InvalidHomeModelError",
    "InvalidSceneError",
    "InvalidActionParametersError",
    "InvalidDeviceDefinitionError",
    "InvalidDeviceStateError",
    "InvalidStateChangeError",
    "Room",
    "Scene",
    "SceneResult",
    "StateTransition",
    "UnknownDeviceError",
    "UnknownHomeActionError",
    "UnknownSceneError",
    "UnsupportedDeviceActionError",
    "create_default_fixture",
    "describe_command",
]
