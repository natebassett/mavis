"""Shared validation for capability and home contracts."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any

_IDENTIFIER_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")


def normalise_identifier(
    value: str, field: str, error: type[Exception], *, report_empty: bool = False
) -> str:
    """Return the canonical ASCII identifier."""
    if not isinstance(value, str):
        raise error(f"{field} must be a string, not {type(value).__name__}.")

    identifier = value.strip().lower()
    if report_empty and not identifier:
        raise error(f"{field} must not be empty.")
    if not _IDENTIFIER_PATTERN.fullmatch(identifier):
        raise error(
            f"{field} must start with a letter and contain only letters, "
            "numbers, underscores, or hyphens."
        )
    return identifier


def normalise_name(value: str, field: str, error: type[Exception]) -> str:
    """Return a trimmed, non-empty name."""
    if not isinstance(value, str) or not value.strip():
        raise error(f"{field} must be a non-empty string.")
    return value.strip()


def as_tuple[T](value: Iterable[T], field: str, error: type[Exception]) -> tuple[T, ...]:
    """Convert a model collection to a tuple."""
    if isinstance(value, (str, bytes)):
        raise error(f"{field} must be an iterable of models.")
    try:
        return tuple(value)
    except TypeError as cause:
        raise error(f"{field} must be an iterable of models.") from cause


def freeze_mapping(
    value: Mapping[str, Any],
    field: str,
    error: type[Exception],
    *,
    normalise_keys: bool = False,
    deep: bool = True,
) -> Mapping[str, Any]:
    """Copy and freeze a mapping, optionally normalising its top-level keys."""
    _require_mapping(value, field, error)
    frozen = {}
    for key, item in value.items():
        if normalise_keys:
            key = normalise_identifier(key, f"{field} key", error)
            if key in frozen:
                raise error(f"{field} must not contain duplicate normalised keys.")
        frozen[key] = _freeze_value(item) if deep else item
    return MappingProxyType(frozen)


def copy_result_data(
    value: Mapping[str, Any], field: str, error: type[Exception]
) -> Mapping[str, Any]:
    """Copy result containers into JSON-friendly types and freeze the outer mapping."""
    _require_mapping(value, field, error)
    return MappingProxyType(_copy_result_value(value))


def _require_mapping(value: object, field: str, error: type[Exception]) -> None:
    if not isinstance(value, Mapping):
        raise error(f"{field} must be a mapping.")


def _freeze_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_value(item) for item in value)
    return value


def _copy_result_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _copy_result_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_copy_result_value(item) for item in value)
    if isinstance(value, (list, set, frozenset)):
        return [_copy_result_value(item) for item in value]
    return value


def set_fields(instance: object, **fields: Any) -> None:
    """Set validated fields during frozen dataclass initialisation."""
    for name, value in fields.items():
        object.__setattr__(instance, name, value)
