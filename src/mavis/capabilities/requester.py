"""Who a request comes from, and how sure Mavis is about it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from mavis.capabilities.errors import InvalidCapabilityRequestError
from mavis.validation import normalise_identifier, set_fields

# Below this, a person is treated as unknown. Typed input is certain; a voice match never is.
CERTAIN_ENOUGH = 0.8


class IdentificationMethod(StrEnum):
    """How Mavis worked out who is asking."""

    TYPED = "typed"
    VOICE = "voice"
    PHONE = "phone"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Requester:
    """The household member asking, from 0 (no idea) to 1 (certain). The default is a stranger.

    It holds no role, so a request cannot give itself one: the household decides roles.
    """

    member_id: str | None = None
    method: IdentificationMethod = IdentificationMethod.UNKNOWN
    confidence: float = 0.0

    def __post_init__(self) -> None:
        error = InvalidCapabilityRequestError
        if self.member_id is not None:
            set_fields(self, member_id=normalise_identifier(self.member_id, "member_id", error))
        try:
            set_fields(self, method=IdentificationMethod(self.method))
        except ValueError as cause:
            raise error(f"method must be an IdentificationMethod, not {self.method!r}.") from cause
        # Written so that NaN, which fails every comparison, is refused too.
        if isinstance(self.confidence, bool) or not (
            isinstance(self.confidence, (int, float)) and 0 <= self.confidence <= 1
        ):
            raise error("confidence must be a number from 0 to 1.")

    @property
    def known_member_id(self) -> str | None:
        """The member's ID, or None if Mavis is not sure enough who this is."""
        certain = self.confidence >= CERTAIN_ENOUGH
        return self.member_id if certain and self.method != IdentificationMethod.UNKNOWN else None
