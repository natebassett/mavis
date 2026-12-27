"""The path every action takes, using the real home, registry and safety rules."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from mavis.actions import ActionNotWaitingError, ActionService, SafetyPolicy, Stage
from mavis.capabilities import CapabilityConfiguration, CapabilityRegistry, Requester
from mavis.clock import ManualClock, numbered_ids
from mavis.home import HomeCapability, HomeSimulator

OWNER = Requester("mavis-owner", "typed", 1.0)
OWNER_BY_VOICE = Requester("mavis-owner", "voice", 1.0)
STRANGER = Requester()
LAMP, LOCK = "living-room-lamp", "entrance-door-lock"


class House:
    """An action service with everything it is built from, and shortcuts for common requests."""

    def __init__(self):
        self.clock = ManualClock(datetime(2026, 1, 1, tzinfo=UTC))
        self.simulator = HomeSimulator.with_default_fixture()
        self.registry = CapabilityRegistry([HomeCapability(self.simulator)], clock=self.clock)
        self.service = ActionService(
            self.registry,
            SafetyPolicy(self.simulator.home),
            clock=self.clock,
            new_id=numbered_ids(),
        )

    def ask(self, action, requester=OWNER, **parameters):
        return self.service.submit("home", action, parameters, requester)

    def lamp_on(self, requester=OWNER):
        return self.ask("set-power", requester, device_id=LAMP, power=True)

    def unlock(self, requester=OWNER):
        return self.ask("set-lock-state", requester, device_id=LOCK, locked=False)

    def read_lock(self):
        return self.ask("read-state", device_id=LOCK)

    @property
    def locked(self):
        return self.simulator.state_for(LOCK).values["locked"]

    @property
    def lamp_is_on(self):
        return self.simulator.state_for(LAMP).values["power"]


@pytest.fixture
def house():
    return House()


def test_an_allowed_action_runs_at_once(house):
    done = house.lamp_on()

    assert (done.stage, done.message) == (Stage.SUCCEEDED, "Turned on the Living Room Lamp.")
    assert done.request.request_id == done.result.request_id == "request-1"
    assert house.lamp_is_on


def test_a_scene_runs_as_one_action(house):
    done = house.ask("apply-scene", scene_id="bedtime")

    assert done.stage is Stage.SUCCEEDED
    assert len(done.steps) == 5
    assert done.summary.endswith(
        "turn off the Kitchen Coffee Switch and lock the Entrance Door Lock"
    )


def test_a_high_risk_action_waits_for_approval(house):
    waiting = house.unlock()

    assert waiting.stage is Stage.WAITING
    assert waiting.message == (
        "This would unlock the Entrance Door Lock. "
        "It is high risk to unlock the Entrance Door Lock. Shall I go ahead?"
    )
    assert house.service.waiting() == (waiting,)
    assert house.locked

    done = house.service.approve(waiting.request.request_id, OWNER)
    assert (done.stage, house.locked) == (Stage.SUCCEEDED, False)
    assert house.service.waiting() == ()


@pytest.mark.parametrize("approver", [STRANGER, OWNER_BY_VOICE])
def test_the_wrong_approver_changes_nothing_and_the_right_one_still_can(house, approver):
    request_id = house.unlock().request.request_id

    assert house.service.approve(request_id, approver).stage is Stage.WAITING
    assert house.locked
    assert house.service.approve(request_id, OWNER).stage is Stage.SUCCEEDED


def test_an_approval_works_once_and_only_before_it_expires(house):
    first, second = house.unlock(), house.unlock()
    house.service.approve(first.request.request_id, OWNER)
    house.clock.advance(seconds=119)
    assert house.service.waiting() == (second,)
    house.clock.advance(seconds=1)

    for request_id in (first.request.request_id, second.request.request_id, "made-up"):
        with pytest.raises(ActionNotWaitingError):
            house.service.approve(request_id, OWNER)


def test_a_cancelled_action_never_runs(house):
    request_id = house.unlock().request.request_id

    cancelled = house.service.cancel(request_id, STRANGER)

    assert cancelled.stage is Stage.CANCELLED
    assert cancelled.message == "Cancelled. I will not unlock the Entrance Door Lock."
    with pytest.raises(ActionNotWaitingError):
        house.service.approve(request_id, OWNER)
    assert house.locked


def test_an_action_that_changed_after_the_question_is_refused(house):
    waiting = house.unlock()
    house.registry.configure(CapabilityConfiguration("home", enabled=False))

    done = house.service.approve(waiting.request.request_id, OWNER)

    assert done.stage is Stage.REFUSED
    assert "changed since I asked" in done.message
    assert house.locked


def test_refusals_never_reach_the_home(house):
    with patch.object(house.registry, "execute") as execute:
        refused = [
            house.unlock(STRANGER),
            house.ask("read-state", STRANGER, device_id=LOCK),
            house.ask("fly", device_id=LAMP),
            house.ask("set-power", device_id="garage-light", power=True),
            house.service.submit("teapot", "pour", {}, OWNER),
        ]
    assert {action.stage for action in refused} == {Stage.REFUSED}
    execute.assert_not_called()


def test_emergency_stop_cancels_waiting_actions_and_blocks_every_change(house):
    waiting = house.unlock()

    assert house.service.stop(STRANGER).stage is Stage.SUCCEEDED

    with pytest.raises(ActionNotWaitingError):
        house.service.approve(waiting.request.request_id, OWNER)
    assert [house.lamp_on().stage, house.unlock().stage] == [Stage.REFUSED] * 2
    assert house.read_lock().stage is Stage.SUCCEEDED
    assert (house.locked, house.lamp_is_on) == (True, False)


@pytest.mark.parametrize("person", [STRANGER, OWNER_BY_VOICE])
def test_only_the_owner_can_lift_a_stop_or_a_dry_run(house, person):
    house.service.stop(OWNER)
    house.service.set_dry_run(True, STRANGER)

    assert house.service.resume(person).stage is Stage.REFUSED
    assert house.service.set_dry_run(False, person).stage is Stage.REFUSED
    assert (house.service.stopped, house.service.dry_run) == (True, True)

    house.service.resume(OWNER)
    house.service.set_dry_run(False, OWNER)
    assert house.lamp_on().stage is Stage.SUCCEEDED


def test_dry_run_explains_changes_but_still_answers_questions(house):
    house.service.set_dry_run(True, OWNER)

    assert house.lamp_on().message == (
        "Dry run: nothing changed. I would turn on the Living Room Lamp."
    )
    unlock = house.unlock()
    assert unlock.stage is Stage.DRY_RUN
    assert unlock.message.endswith("I would ask you first, then unlock the Entrance Door Lock.")
    assert house.read_lock().stage is Stage.SUCCEEDED
    assert (house.locked, house.lamp_is_on) == (True, False)


def test_dry_run_also_holds_an_action_approved_after_it_began(house):
    request_id = house.unlock().request.request_id
    house.service.set_dry_run(True, OWNER)

    assert house.service.approve(request_id, OWNER).stage is Stage.DRY_RUN
    assert house.locked


def test_a_bug_is_raised_and_not_reported_as_success(house):
    with patch.object(house.registry, "execute", side_effect=RuntimeError("bug")):
        with pytest.raises(RuntimeError):
            house.lamp_on()


def test_the_same_requests_give_the_same_actions_every_time():
    def play(house):
        waiting = house.unlock()
        house.clock.advance(seconds=5)
        return [waiting, house.service.approve(waiting.request.request_id, OWNER), house.lamp_on()]

    assert play(House()) == play(House())
