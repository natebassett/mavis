"""Immutable domain models for the simulated home."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from mavis.capabilities import Requester
from mavis.home.errors import InvalidHomeModelError
from mavis.validation import (
    as_tuple,
    freeze_mapping,
    normalise_identifier,
    normalise_name,
    set_fields,
)


class DeviceType(StrEnum):
    """The first device categories represented in the simulated home."""

    LIGHT = "light"
    SWITCH = "switch"
    LOCK = "lock"
    SENSOR = "sensor"


class DeviceAction(StrEnum):
    """Actions a device may declare as supported."""

    READ_STATE = "read-state"
    SET_POWER = "set-power"
    SET_BRIGHTNESS = "set-brightness"
    SET_LOCK_STATE = "set-lock-state"


class HouseholdRole(StrEnum):
    """What a person is to the household, which decides what they may do."""

    OWNER = "owner"
    MEMBER = "member"
    GUEST = "guest"


@dataclass(frozen=True, slots=True)
class Room:
    """A named physical area inside a MAVIS household."""

    room_id: str
    name: str

    def __post_init__(self) -> None:
        set_fields(
            self,
            room_id=normalise_identifier(self.room_id, "room_id", InvalidHomeModelError),
            name=normalise_name(self.name, "name", InvalidHomeModelError),
        )


@dataclass(frozen=True, slots=True)
class HouseholdMember:
    """A person known to the household model without authentication data."""

    member_id: str
    display_name: str
    role: HouseholdRole = HouseholdRole.MEMBER

    def __post_init__(self) -> None:
        set_fields(
            self,
            member_id=normalise_identifier(self.member_id, "member_id", InvalidHomeModelError),
            display_name=normalise_name(self.display_name, "display_name", InvalidHomeModelError),
        )

        try:
            role = HouseholdRole(self.role)
        except ValueError as error:
            raise InvalidHomeModelError(
                f"role must be a HouseholdRole, not {self.role!r}."
            ) from error

        set_fields(self, role=role)


@dataclass(frozen=True, slots=True)
class Device:
    """Static metadata and declared action support for one household device."""

    device_id: str
    name: str
    device_type: DeviceType
    room_id: str
    supported_actions: frozenset[DeviceAction] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        set_fields(
            self,
            device_id=normalise_identifier(self.device_id, "device_id", InvalidHomeModelError),
            name=normalise_name(self.name, "name", InvalidHomeModelError),
            room_id=normalise_identifier(self.room_id, "room_id", InvalidHomeModelError),
        )

        try:
            device_type = DeviceType(self.device_type)
        except ValueError as error:
            raise InvalidHomeModelError(
                f"device_type must be a DeviceType, not {self.device_type!r}."
            ) from error

        try:
            supported_actions = frozenset(DeviceAction(action) for action in self.supported_actions)
        except (TypeError, ValueError) as error:
            raise InvalidHomeModelError(
                "supported_actions must contain DeviceAction values."
            ) from error

        set_fields(self, device_type=device_type, supported_actions=supported_actions)


@dataclass(frozen=True, slots=True)
class DeviceState:
    """An immutable state snapshot for a device, held separately from metadata."""

    device_id: str
    values: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        set_fields(
            self,
            device_id=normalise_identifier(self.device_id, "device_id", InvalidHomeModelError),
            values=freeze_mapping(
                self.values, "values", InvalidHomeModelError, normalise_keys=True, deep=False
            ),
        )


@dataclass(frozen=True, slots=True)
class Home:
    """A validated, immutable description of one MAVIS household."""

    home_id: str
    name: str
    rooms: tuple[Room, ...] = field(default_factory=tuple)
    members: tuple[HouseholdMember, ...] = field(default_factory=tuple)
    devices: tuple[Device, ...] = field(default_factory=tuple)
    _rooms_by_id: Mapping[str, Room] = field(init=False, repr=False, compare=False)
    _devices_by_id: Mapping[str, Device] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        set_fields(
            self,
            home_id=normalise_identifier(self.home_id, "home_id", InvalidHomeModelError),
            name=normalise_name(self.name, "name", InvalidHomeModelError),
        )

        rooms = as_tuple(self.rooms, "rooms", InvalidHomeModelError)
        members = as_tuple(self.members, "members", InvalidHomeModelError)
        devices = as_tuple(self.devices, "devices", InvalidHomeModelError)

        if not all(isinstance(room, Room) for room in rooms):
            raise InvalidHomeModelError("rooms must contain Room values.")

        if not all(isinstance(member, HouseholdMember) for member in members):
            raise InvalidHomeModelError("members must contain HouseholdMember values.")

        if not all(isinstance(device, Device) for device in devices):
            raise InvalidHomeModelError("devices must contain Device values.")

        rooms_by_id = {room.room_id: room for room in rooms}
        devices_by_id = {device.device_id: device for device in devices}
        if len(rooms_by_id) != len(rooms):
            raise InvalidHomeModelError("rooms must not contain duplicate IDs.")
        if len({member.member_id for member in members}) != len(members):
            raise InvalidHomeModelError("members must not contain duplicate IDs.")
        if len(devices_by_id) != len(devices):
            raise InvalidHomeModelError("devices must not contain duplicate IDs.")

        unknown_room_ids = {
            device.room_id for device in devices if device.room_id not in rooms_by_id
        }

        if unknown_room_ids:
            unknown_rooms = ", ".join(sorted(unknown_room_ids))
            raise InvalidHomeModelError(
                f"Every device must belong to a known room; unknown: {unknown_rooms}."
            )

        set_fields(
            self,
            rooms=rooms,
            members=members,
            devices=devices,
            _rooms_by_id=MappingProxyType(rooms_by_id),
            _devices_by_id=MappingProxyType(devices_by_id),
        )

    def room_by_id(self, room_id: str) -> Room | None:
        """Return a room by ID if it exists."""
        return self._rooms_by_id.get(
            normalise_identifier(room_id, "room_id", InvalidHomeModelError)
        )

    def role_of(self, requester: Requester) -> HouseholdRole:
        """Return a requester's role; anyone Mavis is not sure about is a guest."""
        known_id = requester.known_member_id
        roles = {member.member_id: member.role for member in self.members}
        return roles.get(known_id, HouseholdRole.GUEST)

    def device_by_id(self, device_id: str) -> Device | None:
        """Return a device by ID if it exists."""
        return self._devices_by_id.get(
            normalise_identifier(device_id, "device_id", InvalidHomeModelError)
        )
