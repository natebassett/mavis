"""The safety rules: who may do what, and when Mavis must ask first."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from mavis.capabilities import IdentificationMethod, PlannedStep, Requester, RiskLevel
from mavis.home import Home, HouseholdRole

# The riskiest step each role may ask for.
_HIGHEST_RISK = {
    HouseholdRole.OWNER: RiskLevel.HIGH,
    HouseholdRole.MEMBER: RiskLevel.HIGH,
    HouseholdRole.GUEST: RiskLevel.LOW,
}


class Verdict(StrEnum):
    """What may happen to a planned action."""

    ALLOW = "allow"
    CONFIRM = "confirm"
    REFUSE = "refuse"


@dataclass(frozen=True, slots=True)
class Decision:
    """A verdict and the reason for it, in words the user can read."""

    verdict: Verdict
    risk: RiskLevel
    reason: str


class SafetyPolicy:
    """Judges planned steps by their risk and the asker's role in the household."""

    def __init__(self, home: Home) -> None:
        self._home = home

    def decide(self, requester: Requester, steps: Sequence[PlannedStep]) -> Decision:
        """Judge every step; the riskiest one decides for all of them."""
        riskiest = max(steps, key=lambda step: step.risk)
        risk = riskiest.risk
        if risk > _HIGHEST_RISK[self._home.role_of(requester)]:
            if requester.known_member_id is None:
                reason = f"I am not sure who is asking, so I will not {riskiest.summary}."
            else:
                reason = f"Guests may not {riskiest.summary}."
            return Decision(Verdict.REFUSE, risk, reason)
        if risk is RiskLevel.HIGH:
            return Decision(Verdict.CONFIRM, risk, f"It is high risk to {riskiest.summary}.")
        reason = f"The risk is {risk.name.lower()}, so I did not need to ask."
        return Decision(Verdict.ALLOW, risk, reason)

    def decide_approval(self, approver: Requester, steps: Sequence[PlannedStep]) -> Decision:
        """Judge whether this person may approve the steps."""
        decision = self.decide(approver, steps)
        if decision.verdict is not Verdict.CONFIRM:
            return decision
        # A recording could copy a voice, so it never approves a high-risk step.
        if approver.method is IdentificationMethod.VOICE:
            reason = "A voice alone cannot approve this. Please type it or use your phone."
            return Decision(Verdict.REFUSE, decision.risk, reason)
        return Decision(Verdict.ALLOW, decision.risk, "The answer was yes.")

    def may_keep_personal_data(self, requester: Requester) -> bool:
        """Whether this person may have memories, reminders and other things of their own.

        Each person only ever reaches what is theirs, so this does not open anyone else's.
        """
        return self._home.role_of(requester) is not HouseholdRole.GUEST

    def may_use_memories(self, requester: Requester) -> bool:
        """Whether this person may read or add memories.

        Memories do not yet say whose they are, so only the owner may.
        """
        return self._home.role_of(requester) is HouseholdRole.OWNER

    def may_see_records(self, requester: Requester) -> bool:
        """Whether this person may ask what Mavis has done, which can show who was home."""
        return self._home.role_of(requester) is not HouseholdRole.GUEST

    def may_lift_limits(self, requester: Requester) -> bool:
        """Whether this person may end an emergency stop or a dry run."""
        is_owner = self._home.role_of(requester) is HouseholdRole.OWNER
        return is_owner and requester.method is not IdentificationMethod.VOICE
