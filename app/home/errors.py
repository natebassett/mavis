"""Errors raised by the digital-home domain model."""


class DigitalHomeError(Exception):
    """Base class for MAVIS digital-home errors."""


class InvalidHomeModelError(DigitalHomeError, ValueError):
    """Raised when a household, room, device, or state model is invalid."""


class HomeSimulationError(DigitalHomeError):
    """Base class for errors produced by the in-memory home simulator."""


class UnknownDeviceError(HomeSimulationError, LookupError):
    """Raised when simulator state is requested for an unknown device."""


class UnknownRoomError(HomeSimulationError, LookupError):
    """Raised when simulator state is requested for an unknown room."""


class InvalidStateChangeError(HomeSimulationError, ValueError):
    """Raised when a requested state change cannot form a valid snapshot."""
