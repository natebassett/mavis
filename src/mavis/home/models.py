"""Immutable domain models for MAVIS's simulated digital home.

These models describe *what exists* in a household. They intentionally do not
perform an action, mutate state, or decide whether an action is safe. Those
behaviours belong to later Phase 2 components.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from mavis.home.errors import InvalidHomeModelError


_IDENTIFIER_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
_EMPTY_MAPPING: Mapping[str, Any] = MappingProxyType({})


def _normalise_identifier(value: str, field_name: str) -> str:
    """Return a canonical domain identifier or raise a useful model error."""
    if not isinstance(value, str):
        raise InvalidHomeModelError(
            f"{field_name} must be a string, not {type(value).__name__}."
        )

    identifier = value.strip().lower()

    if not _IDENTIFIER_PATTERN.fullmatch(identifier):
        raise InvalidHomeModelError(
            f"{field_name} must start with a letter and contain only letters, "
            "numbers, underscores, or hyphens."
        )

    return identifier


def _normalise_name(value: str, field_name: str) -> str:
    """Return a trimmed display name or reject an empty/non-string value."""
    if not isinstance(value, str) or not value.strip():
        raise InvalidHomeModelError(f"{field_name} must be a non-empty string.")

    return value.strip()


def _freeze_mapping(value: Mapping[str, Any], field_name: str) -> Mapping[str, Any]:
    """Make a shallow immutable copy of state or metadata values."""
    if not isinstance(value, Mapping):
        raise InvalidHomeModelError(f"{field_name} must be a mapping.")

    if not value:
        return _EMPTY_MAPPING

    frozen_value: dict[str, Any] = {}

    for key, item in value.items():
        normalised_key = _normalise_identifier(key, f"{field_name} key")

        if normalised_key in frozen_value:
            raise InvalidHomeModelError(
                f"{field_name} must not contain duplicate normalised keys."
            )

        frozen_value[normalised_key] = item

    return MappingProxyType(frozen_value)


def _as_tuple(value: Iterable[Any], field_name: str) -> tuple[Any, ...]:
    """Convert an iterable to an immutable tuple with a clear error on misuse."""
    if isinstance(value, (str, bytes)):
        raise InvalidHomeModelError(f"{field_name} must be an iterable of models.")

    try:
        return tuple(value)
    except TypeError as error:
        raise InvalidHomeModelError(
            f"{field_name} must be an iterable of models."
        ) from error


def _ensure_unique_identifiers(
    models: Iterable[Any], identifier_attribute: str, field_name: str
) -> None:
    """Reject duplicate identifiers in one household collection."""
    identifiers = [getattr(model, identifier_attribute) for model in models]

    if len(identifiers) != len(set(identifiers)):
        raise InvalidHomeModelError(f"{field_name} must not contain duplicate IDs.")


class DeviceType(str, Enum):
    """The first device categories represented in the simulated home."""

    LIGHT = "light"
    SWITCH = "switch"
    LOCK = "lock"
    SENSOR = "sensor"


class DeviceAction(str, Enum):
    """Actions a device may declare as supported.

    Whether an action is permitted for a specific type is enforced by the
    device-action rules section, not by this static domain model.
    """

    READ_STATE = "read-state"
    SET_POWER = "set-power"
    SET_BRIGHTNESS = "set-brightness"
    SET_LOCK_STATE = "set-lock-state"


class HouseholdRole(str, Enum):
    """A household role recorded for future policy decisions."""

    OWNER = "owner"
    MEMBER = "member"
    GUEST = "guest"


@dataclass(frozen=True, slots=True)
class Room:
    """A named physical area inside a MAVIS household."""

    room_id: str
    name: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "room_id",
            _normalise_identifier(self.room_id, "room_id"),
        )
        object.__setattr__(self, "name", _normalise_name(self.name, "name"))


@dataclass(frozen=True, slots=True)
class HouseholdMember:
    """A person known to the household model without authentication data."""

    member_id: str
    display_name: str
    role: HouseholdRole = HouseholdRole.MEMBER

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "member_id",
            _normalise_identifier(self.member_id, "member_id"),
        )
        object.__setattr__(
            self,
            "display_name",
            _normalise_name(self.display_name, "display_name"),
        )

        try:
            role = HouseholdRole(self.role)
        except ValueError as error:
            raise InvalidHomeModelError(
                f"role must be a HouseholdRole, not {self.role!r}."
            ) from error

        object.__setattr__(self, "role", role)


@dataclass(frozen=True, slots=True)
class Device:
    """Static metadata and declared action support for one household device."""

    device_id: str
    name: str
    device_type: DeviceType
    room_id: str
    supported_actions: frozenset[DeviceAction] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "device_id",
            _normalise_identifier(self.device_id, "device_id"),
        )
        object.__setattr__(self, "name", _normalise_name(self.name, "name"))
        object.__setattr__(
            self,
            "room_id",
            _normalise_identifier(self.room_id, "room_id"),
        )

        try:
            device_type = DeviceType(self.device_type)
        except ValueError as error:
            raise InvalidHomeModelError(
                f"device_type must be a DeviceType, not {self.device_type!r}."
            ) from error

        try:
            supported_actions = frozenset(
                DeviceAction(action) for action in self.supported_actions
            )
        except (TypeError, ValueError) as error:
            raise InvalidHomeModelError(
                "supported_actions must contain DeviceAction values."
            ) from error

        object.__setattr__(self, "device_type", device_type)
        object.__setattr__(self, "supported_actions", supported_actions)


@dataclass(frozen=True, slots=True)
class DeviceState:
    """An immutable state snapshot for a device, held separately from metadata."""

    device_id: str
    values: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "device_id",
            _normalise_identifier(self.device_id, "device_id"),
        )
        object.__setattr__(self, "values", _freeze_mapping(self.values, "values"))


@dataclass(frozen=True, slots=True)
class Home:
    """A validated, immutable description of one MAVIS household."""

    home_id: str
    name: str
    rooms: tuple[Room, ...] = field(default_factory=tuple)
    members: tuple[HouseholdMember, ...] = field(default_factory=tuple)
    devices: tuple[Device, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "home_id",
            _normalise_identifier(self.home_id, "home_id"),
        )
        object.__setattr__(self, "name", _normalise_name(self.name, "name"))

        rooms = _as_tuple(self.rooms, "rooms")
        members = _as_tuple(self.members, "members")
        devices = _as_tuple(self.devices, "devices")

        if not all(isinstance(room, Room) for room in rooms):
            raise InvalidHomeModelError("rooms must contain Room values.")

        if not all(isinstance(member, HouseholdMember) for member in members):
            raise InvalidHomeModelError(
                "members must contain HouseholdMember values."
            )

        if not all(isinstance(device, Device) for device in devices):
            raise InvalidHomeModelError("devices must contain Device values.")

        _ensure_unique_identifiers(rooms, "room_id", "rooms")
        _ensure_unique_identifiers(members, "member_id", "members")
        _ensure_unique_identifiers(devices, "device_id", "devices")

        known_room_ids = {room.room_id for room in rooms}
        unknown_room_ids = {
            device.room_id for device in devices if device.room_id not in known_room_ids
        }

        if unknown_room_ids:
            unknown_rooms = ", ".join(sorted(unknown_room_ids))
            raise InvalidHomeModelError(
                f"Every device must belong to a known room; unknown: {unknown_rooms}."
            )

        object.__setattr__(self, "rooms", rooms)
        object.__setattr__(self, "members", members)
        object.__setattr__(self, "devices", devices)

    def room_by_id(self, room_id: str) -> Room | None:
        """Return a room by canonical identifier, if the household contains it."""
        normalised_room_id = _normalise_identifier(room_id, "room_id")
        return next(
            (room for room in self.rooms if room.room_id == normalised_room_id),
            None,
        )

    def device_by_id(self, device_id: str) -> Device | None:
        """Return a device by canonical identifier, if the household contains it."""
        normalised_device_id = _normalise_identifier(device_id, "device_id")
        return next(
            (
                device
                for device in self.devices
                if device.device_id == normalised_device_id
            ),
            None,
        )
