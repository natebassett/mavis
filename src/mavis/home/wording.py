"""Turns device commands and states into plain English."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mavis.home.models import Device, DeviceAction
from mavis.home.rules import DeviceCommand

_PAST_TENSE = {"turn": "Turned", "set": "Set", "lock": "Locked", "unlock": "Unlocked"}


def describe_command(device: Device, command: DeviceCommand) -> str:
    """Return a command as an instruction, such as "turn on the Kitchen Main Light"."""
    match command.action:
        case DeviceAction.SET_POWER:
            return f"turn {'on' if command.parameters['power'] else 'off'} the {device.name}"
        case DeviceAction.SET_BRIGHTNESS:
            return f"set the {device.name} to {command.parameters['brightness']}% brightness"
        case DeviceAction.SET_LOCK_STATE:
            return f"{'lock' if command.parameters['locked'] else 'unlock'} the {device.name}"
        case _:
            return f"check the {device.name}"


def describe_change(device: Device, command: DeviceCommand, state: Mapping[str, Any]) -> str:
    """Say what a finished command did, such as "Turned on the Kitchen Main Light."."""
    verb, rest = describe_command(device, command).split(" ", 1)
    done = f"{_PAST_TENSE[verb]} {rest}."
    if command.action is DeviceAction.SET_BRIGHTNESS and not state["power"]:
        done += " It is switched off at the moment."
    return done


def describe_no_change(device: Device, command: DeviceCommand) -> str:
    """Say the command was not needed, such as "The Entrance Door Lock is already locked."."""
    ((key, value),) = command.parameters.items()
    return f"The {device.name} is already {_describe_field(key, value)}."


def describe_state(device: Device, state: Mapping[str, Any]) -> str:
    """Say how a device is, such as "The Living Room Lamp is on, at 35% brightness."."""
    parts = [_describe_field(key, value) for key, value in state.items()]
    return f"The {device.name} {'is' if _has_status(state) else 'reads'} {', '.join(parts)}."


def _has_status(state: Mapping[str, Any]) -> bool:
    return "power" in state or "locked" in state


def _describe_field(key: str, value: Any) -> str:
    match key:
        case "power":
            return "on" if value else "off"
        case "brightness":
            return f"at {value}% brightness"
        case "locked":
            return "locked" if value else "unlocked"
        case "temperature-celsius":
            return f"{value:g} °C"
        case "motion-detected":
            return "motion detected" if value else "no motion"
        case _:
            return f"{key.replace('-', ' ')} {value}"
