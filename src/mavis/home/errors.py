"""Errors raised by the digital-home domain model."""


class DigitalHomeError(Exception):
    """Base class for MAVIS digital-home errors."""


class InvalidHomeModelError(DigitalHomeError, ValueError):
    """Raised when a household, room, device, or state model is invalid."""


class HomeSimulationError(DigitalHomeError):
    """Base class for errors produced by the in-memory home simulator."""


class UnknownDeviceError(HomeSimulationError, LookupError):
    """Raised when simulator state is requested for an unknown device."""


class DeviceUnavailableError(HomeSimulationError):
    """Raised when a device does not respond."""


class UnknownRoomError(HomeSimulationError, LookupError):
    """Raised when simulator state is requested for an unknown room."""


class InvalidStateChangeError(HomeSimulationError, ValueError):
    """Raised when a requested state change cannot form a valid snapshot."""


class DeviceActionValidationError(HomeSimulationError, ValueError):
    """Base class for invalid device commands, declarations, or state."""


class UnsupportedDeviceActionError(DeviceActionValidationError):
    """Raised when a device does not support a requested action."""


class UnknownHomeActionError(HomeSimulationError, LookupError):
    """Raised when the home has no action with the requested name."""


class InvalidActionParametersError(DeviceActionValidationError):
    """Raised when device-action parameters are missing or invalid."""


class InvalidDeviceStateError(DeviceActionValidationError):
    """Raised when device state does not satisfy its type contract."""


class InvalidDeviceDefinitionError(DeviceActionValidationError):
    """Raised when a device declares actions its type cannot support."""


class InvalidSceneError(DeviceActionValidationError):
    """Raised when a scene definition or outcome breaks the scene contract."""


class UnknownSceneError(HomeSimulationError, LookupError):
    """Raised when a named scene is absent from the simulator fixture."""
