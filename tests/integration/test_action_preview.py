"""Previewing home requests through the registry, without changing anything."""

import pytest

from mavis.capabilities import (
    CapabilityConfiguration,
    CapabilityContractError,
    CapabilityPreview,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityStatus,
    InvalidCapabilityRequestError,
    PlannedStep,
    RiskLevel,
)
from mavis.home import HomeCapability, HomeSimulator
from tests.support.capabilities import EchoCapability


@pytest.fixture
def home():
    simulator = HomeSimulator.with_default_fixture()
    return CapabilityRegistry([HomeCapability(simulator)]), simulator


def request(action, **parameters):
    return CapabilityRequest("home", action, parameters)


def test_single_action_preview_describes_the_change_without_making_it(home):
    registry, simulator = home
    before = simulator.snapshot()

    preview = registry.preview(request("set-power", device_id="living-room-lamp", power=True))

    assert preview.steps == (
        PlannedStep(
            action="set-power",
            target="living-room-lamp",
            summary="turn on the Living Room Lamp",
            risk=RiskLevel.LOW,
            read_only=False,
            parameters={"power": True},
            changes={"power": True},
        ),
    )
    assert simulator.snapshot() == before


def test_scene_preview_lists_every_command_in_order(home):
    registry, simulator = home
    registry.execute(request("set-lock-state", device_id="entrance-door-lock", locked=False))
    before = simulator.snapshot()

    steps = registry.preview(request("apply-scene", scene_id="bedtime")).steps

    assert [step.summary for step in steps] == [
        "turn off the Kitchen Main Light",
        "turn off the Living Room Lamp",
        "turn off the Bedroom Light",
        "turn off the Kitchen Coffee Switch",
        "lock the Entrance Door Lock",
    ]
    assert [dict(step.changes) for step in steps] == [{}, {}, {}, {}, {"locked": True}]
    assert simulator.snapshot() == before


@pytest.mark.parametrize(
    "asked",
    [
        request("set-brightness", device_id="bedroom-light", brightness=70),
        request("read-state", device_id="living-room-sensor"),
        request("apply-scene", scene_id="movie-time"),
    ],
)
def test_preview_matches_what_execution_then_does(home, asked):
    registry, _ = home
    steps = registry.preview(asked).steps
    data = registry.execute(asked).data

    outcomes = data.get("results", (data,))
    assert [step.target for step in steps] == [outcome["device_id"] for outcome in outcomes]
    assert [set(step.changes) for step in steps] == [
        set(outcome["changed_fields"]) for outcome in outcomes
    ]
    assert all(step.read_only == (asked.action == "read-state") for step in steps)


@pytest.mark.parametrize(
    "asked",
    [
        request("fly", device_id="living-room-lamp"),
        request("set-power", device_id="living-room-sensor", power=True),
        request("set-power", device_id="garage-light", power=True),
        request("set-brightness", device_id="bedroom-light", brightness=101),
        request("apply-scene", scene_id="unknown"),
        request("apply-scene", scene_id="bedtime", commands=()),
    ],
)
def test_an_impossible_request_gets_the_same_refusal_from_preview_and_execute(home, asked):
    registry, simulator = home
    before = simulator.snapshot()

    preview, result = registry.preview(asked), registry.execute(asked)

    assert preview.steps == ()
    assert (preview.refusal.status, preview.refusal.error_code) == (
        result.status,
        result.error_code,
    )
    assert simulator.snapshot() == before


def test_disabled_capability_is_refused_at_preview(home):
    registry, _ = home
    registry.configure(CapabilityConfiguration("home", enabled=False))

    refusal = registry.preview(request("read-state", device_id="bedroom-light")).refusal

    assert (refusal.status, refusal.error_code) == (
        CapabilityStatus.REJECTED,
        "capability_disabled",
    )


def test_registry_refuses_a_preview_for_another_request():
    class Confused(EchoCapability):
        def preview(self, request):
            return CapabilityPreview("someone-else", super().preview(request).steps)

    with pytest.raises(CapabilityContractError):
        CapabilityRegistry([Confused()]).preview(CapabilityRequest("echo", "say"))


def test_preview_needs_steps_or_a_refusal_and_reads_change_nothing():
    with pytest.raises(InvalidCapabilityRequestError):
        CapabilityPreview("request-1")
    with pytest.raises(InvalidCapabilityRequestError):
        PlannedStep("read-state", "lamp", "check it", RiskLevel.LOW, True, changes={"power": True})
