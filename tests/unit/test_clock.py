"""The replaceable clock and ID source."""

from datetime import UTC, datetime, timedelta

from mavis.capabilities import CapabilityConfiguration, CapabilityRegistry, CapabilityRequest
from mavis.clock import ManualClock, numbered_ids, random_id, system_clock
from tests.support.capabilities import EchoCapability

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_defaults_are_the_real_time_and_unique_ids():
    request = CapabilityRequest("echo", "say")

    assert abs(system_clock() - request.requested_at) < timedelta(seconds=5)
    assert request.requested_at.tzinfo is UTC
    assert random_id() != random_id()


def test_manual_clock_moves_only_when_told():
    clock = ManualClock(NOON)

    assert clock() == clock() == NOON
    clock.advance(minutes=5)
    assert clock() == NOON + timedelta(minutes=5)


def test_numbered_ids_count_up_and_do_not_share_a_counter():
    first, second = numbered_ids(), numbered_ids("scenario")

    assert [first(), first(), second()] == ["request-1", "request-2", "scenario-1"]


def test_registry_stamps_every_result_with_its_clock():
    registry = CapabilityRegistry([EchoCapability()], clock=ManualClock(NOON))
    request = CapabilityRequest("echo", "say", {"value": 1}, request_id="same", requested_at=NOON)

    assert registry.execute(request) == registry.execute(request)
    assert registry.execute(request).completed_at == NOON

    registry.configure(CapabilityConfiguration("echo", enabled=False))
    assert registry.execute(request).completed_at == NOON
