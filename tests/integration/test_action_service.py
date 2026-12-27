"""The path every action takes, using the real home, registry and safety rules."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from mavis.actions import ActionNotWaitingError, ActionService, AuditTrail, SafetyPolicy, Stage
from mavis.capabilities import CapabilityConfiguration, CapabilityRegistry, Requester, Source
from mavis.clock import ManualClock, numbered_ids
from mavis.database import Database
from mavis.home import HomeCapability, HomeSimulator

OWNER = Requester("mavis-owner", "typed", 1.0)
OWNER_BY_VOICE = Requester("mavis-owner", "voice", 1.0)
STRANGER = Requester()
LAMP, LOCK = "living-room-lamp", "entrance-door-lock"


class House:
    """An action service with everything it is built from, and shortcuts for common requests."""

    def __init__(self, folder):
        self.clock = ManualClock(datetime(2026, 1, 1, tzinfo=UTC))
        self.simulator = HomeSimulator.with_default_fixture()
        self.registry = CapabilityRegistry([HomeCapability(self.simulator)], clock=self.clock)
        self.audit = AuditTrail(Database(folder / "mavis.sqlite3"))
        self.service = ActionService(
            self.registry,
            SafetyPolicy(self.simulator.home),
            self.audit,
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
def house(tmp_path):
    return House(tmp_path)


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
        "This would unlock the Entrance Door Lock, which is high risk. Shall I go ahead?"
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
    assert house.audit.recent()[0].stage is Stage.FAILED


def test_the_same_requests_give_the_same_record_every_time(tmp_path):
    def play(house):
        waiting = house.unlock()
        house.clock.advance(seconds=5)
        done = [house.service.approve(waiting.request.request_id, OWNER), house.lamp_on()]
        return waiting, done, [house.audit.events_for(f"request-{number}") for number in (1, 2)]

    assert play(House(tmp_path / "first")) == play(House(tmp_path / "second"))


def stages(house, action):
    return [event.stage for event in house.audit.events_for(action.request.request_id)]


def test_every_stage_is_recorded_against_its_request(house):
    unlock, lamp = house.unlock(), house.lamp_on(STRANGER)
    house.service.approve(unlock.request.request_id, OWNER_BY_VOICE)
    house.service.approve(unlock.request.request_id, OWNER)

    assert stages(house, unlock) == [
        "planned",
        "waiting",
        "waiting",
        "approved",
        "running",
        "succeeded",
    ]
    assert stages(house, lamp) == ["planned", "running", "succeeded"]
    assert stages(house, house.unlock(STRANGER)) == ["planned", "refused"]
    events = house.audit.events_for(unlock.request.request_id)
    assert [event.by for event in events[1:4]] == [OWNER, OWNER_BY_VOICE, OWNER]
    assert events[-1].steps == (
        {
            "action": "set-lock-state",
            "target": "entrance-door-lock",
            "parameters": {"locked": False},
            "changes": {"locked": False},
            "risk": "high",
        },
    )


def test_an_action_can_be_explained_in_plain_english(house):
    waiting = house.unlock(OWNER_BY_VOICE)
    house.clock.advance(seconds=20)
    done = house.service.approve(waiting.request.request_id, OWNER)

    asked, finished = (f"{action.at.astimezone():%H:%M:%S}" for action in (waiting, done))
    day = waiting.at.astimezone()
    assert house.audit.explain(waiting.request.request_id).splitlines() == [
        f"Mavis-owner (voice) asked me to unlock the Entrance Door Lock "
        f"at {day:%H:%M} on {day.day} {day:%B %Y}.",
        f"{asked} Waiting: This would unlock the Entrance Door Lock, which is high risk. "
        "Shall I go ahead?",
        f"{finished} Approved, by mavis-owner (typed): The answer was yes.",
        f"{finished} Succeeded: Unlocked the Entrance Door Lock.",
    ]
    assert house.audit.explain(waiting.request.request_id, OWNER).startswith("You (voice) asked")
    assert house.audit.explain("made-up") is None


@pytest.mark.parametrize(
    ("source", "sentence"),
    [
        (Source.MODEL, "The language model worked that out from what was said."),
        (Source.ROUTINE, "That was a routine I was taught."),
        (Source.PHRASE, None),
        (Source.UNKNOWN, None),
    ],
)
def test_the_record_says_what_chose_an_action(house, source, sentence):
    unlock = {"device_id": "entrance-door-lock", "locked": False}
    action = house.service.submit("home", "set-lock-state", unlock, OWNER, source)
    house.service.approve(action.request.request_id, OWNER)

    events = house.audit.events_for(action.request.request_id)
    assert {event.source for event in events} == {source}
    second_line = house.audit.explain(action.request.request_id).splitlines()[1]
    assert (second_line == sentence) is (sentence is not None)


def test_recent_shows_how_each_request_ended_newest_first(house):
    house.lamp_on()
    house.unlock()
    house.service.stop(STRANGER)
    house.service.resume(OWNER)

    recent = house.audit.recent()
    assert [(event.summary, event.stage) for event in recent] == [
        ("make changes again", "succeeded"),
        ("stop making changes", "succeeded"),
        ("unlock the Entrance Door Lock", "cancelled"),
        ("turn on the Living Room Lamp", "succeeded"),
    ]
    assert house.audit.recent(limit=1) == recent[:1]
    story = house.audit.explain(recent[1].request_id)
    assert story.startswith("Someone I could not identify asked me to stop making changes at ")
    assert "Emergency stop is on" in story


def test_nothing_runs_if_it_cannot_be_recorded(house):
    def fail_when_running(action, by):
        if action.stage is Stage.RUNNING:
            raise OSError("disk full")

    with patch.object(house.audit, "record", side_effect=fail_when_running):
        with pytest.raises(OSError):
            house.lamp_on()
    assert not house.lamp_is_on


def test_a_result_that_cannot_be_recorded_is_still_reported(house):
    def fail_at_the_end(action, by):
        if action.stage is Stage.SUCCEEDED:
            raise OSError("disk full")

    with patch.object(house.audit, "record", side_effect=fail_at_the_end):
        action = house.lamp_on()

    assert house.lamp_is_on
    assert action.stage is Stage.SUCCEEDED
    assert action.message == "Turned on the Living Room Lamp. I could not record the result."


def test_made_up_text_in_an_impossible_request_is_not_recorded(house):
    secret = "the-safe-code-is-4921"
    house.ask("set-power", device_id=secret, power=True)
    house.ask(secret, device_id=LAMP)
    house.service.submit(secret, "set-power", {secret: "x" * 5000}, OWNER)

    for event in house.audit.recent():
        assert event.stage is Stage.REFUSED
        assert "4921" not in repr(house.audit.events_for(event.request_id))
        assert "asked me to do something I cannot do" in house.audit.explain(event.request_id)


def test_limits_hold_even_if_they_cannot_be_recorded(house):
    with patch.object(house.audit, "record", side_effect=OSError("disk full")):
        for change in (
            lambda: house.service.stop(OWNER),
            lambda: house.service.set_dry_run(True, OWNER),
            lambda: house.service.resume(OWNER),
            lambda: house.service.set_dry_run(False, OWNER),
        ):
            with pytest.raises(OSError):
                change()
    assert (house.service.stopped, house.service.dry_run) == (True, True)


def test_the_record_survives_a_restart(house, tmp_path):
    house.lamp_on()

    reopened = AuditTrail(Database(tmp_path / "mavis.sqlite3"))

    assert reopened.recent() == house.audit.recent() != ()
