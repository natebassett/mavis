"""Risk levels and the rules for who may do what."""

import pytest

from mavis.actions import SafetyPolicy, Verdict
from mavis.capabilities import CapabilityRegistry, CapabilityRequest, Requester, RiskLevel
from mavis.home import Home, HomeCapability, HomeSimulator, HouseholdMember, HouseholdRole

DEFAULT = HomeSimulator.with_default_fixture()
HOUSE = Home(
    "test-home",
    "Test Home",
    members=(
        HouseholdMember("olive", "Olive", HouseholdRole.OWNER),
        HouseholdMember("max", "Max", HouseholdRole.MEMBER),
        HouseholdMember("gus", "Gus", HouseholdRole.GUEST),
    ),
)
POLICY = SafetyPolicy(HOUSE)
OWNER, MEMBER, GUEST = (Requester(name, "typed", 1.0) for name in ("olive", "max", "gus"))
OWNER_BY_VOICE = Requester("olive", "voice", 0.95)
OWNER_PERHAPS = Requester("olive", "voice", 0.5)
STRANGER = Requester()


def plan(action, **parameters):
    """Return the real steps the home would take."""
    registry = CapabilityRegistry([HomeCapability(DEFAULT)])
    return registry.preview(CapabilityRequest("home", action, parameters)).steps


LIGHT = plan("set-power", device_id="bedroom-light", power=True)
READ_LIGHT = plan("read-state", device_id="bedroom-light")
COFFEE = plan("set-power", device_id="kitchen-coffee-switch", power=True)
READ_LOCK = plan("read-state", device_id="entrance-door-lock")
READ_SENSOR = plan("read-state", device_id="living-room-sensor")
LOCK = plan("set-lock-state", device_id="entrance-door-lock", locked=True)
UNLOCK = plan("set-lock-state", device_id="entrance-door-lock", locked=False)
BEDTIME = plan("apply-scene", scene_id="bedtime")


@pytest.mark.parametrize(
    ("steps", "risk"),
    [
        (LIGHT, RiskLevel.LOW),
        (READ_LIGHT, RiskLevel.LOW),
        (COFFEE, RiskLevel.MEDIUM),
        (READ_LOCK, RiskLevel.MEDIUM),
        (READ_SENSOR, RiskLevel.MEDIUM),
        (LOCK, RiskLevel.MEDIUM),
        (UNLOCK, RiskLevel.HIGH),
    ],
)
def test_every_home_action_has_a_risk_level(steps, risk):
    assert [step.risk for step in steps] == [risk]


@pytest.mark.parametrize("steps", [LIGHT, READ_LIGHT])
@pytest.mark.parametrize("person", [OWNER, MEMBER, GUEST, STRANGER])
def test_anyone_may_use_the_lights(steps, person):
    assert POLICY.decide(person, steps).verdict is Verdict.ALLOW


@pytest.mark.parametrize("steps", [COFFEE, READ_LOCK, READ_SENSOR, LOCK, BEDTIME])
def test_medium_risk_is_for_the_household_only(steps):
    for person in (OWNER, MEMBER, OWNER_BY_VOICE):
        assert POLICY.decide(person, steps).verdict is Verdict.ALLOW
    for person in (GUEST, STRANGER, OWNER_PERHAPS):
        assert POLICY.decide(person, steps).verdict is Verdict.REFUSE


def test_high_risk_needs_confirmation_and_is_refused_to_guests():
    for person in (OWNER, MEMBER, OWNER_BY_VOICE):
        assert POLICY.decide(person, UNLOCK).verdict is Verdict.CONFIRM
    for person in (GUEST, STRANGER, OWNER_PERHAPS):
        assert POLICY.decide(person, UNLOCK).verdict is Verdict.REFUSE


@pytest.mark.parametrize("position", range(len(BEDTIME) + 1))
def test_one_risky_step_decides_for_the_whole_scene(position):
    steps = (*BEDTIME[:position], *UNLOCK, *BEDTIME[position:])

    assert POLICY.decide(OWNER, steps).verdict is Verdict.CONFIRM
    decision = POLICY.decide(GUEST, steps)
    assert decision.verdict is Verdict.REFUSE
    assert decision.reason == "Guests may not unlock the Entrance Door Lock."


def test_only_a_typed_or_phone_approval_from_the_household_counts():
    for person in (OWNER, MEMBER, Requester("olive", "phone", 1.0)):
        assert POLICY.decide_approval(person, UNLOCK).verdict is Verdict.ALLOW
    for person in (GUEST, STRANGER, OWNER_BY_VOICE, Requester("olive", "voice", 1.0)):
        assert POLICY.decide_approval(person, UNLOCK).verdict is Verdict.REFUSE


def test_only_the_owner_may_lift_limits_and_not_by_voice():
    assert POLICY.may_lift_limits(OWNER)
    assert not any(map(POLICY.may_lift_limits, (MEMBER, GUEST, STRANGER, OWNER_BY_VOICE)))


def test_an_empty_plan_is_never_allowed():
    with pytest.raises(ValueError):
        POLICY.decide(OWNER, ())
