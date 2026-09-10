"""Errors raised by the digital-home domain model."""


class DigitalHomeError(Exception):
    """Base class for MAVIS digital-home errors."""


class InvalidHomeModelError(DigitalHomeError, ValueError):
    """Raised when a household, room, device, or state model is invalid."""
