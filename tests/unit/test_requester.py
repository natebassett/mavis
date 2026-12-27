"""Who is asking, how Mavis knows, and what role that gives them."""

import pytest

from mavis.capabilities import (
    CapabilityRequest,
    IdentificationMethod,
    InvalidCapabilityRequestError,
    Requester,
)
from mavis.home import HouseholdRole, create_default_fixture

HOME = create_default_fixture().home


def test_a_request_without_a_requester_comes_from_a_stranger():
    requester = CapabilityRequest("home", "read-state").requester

    assert requester == Requester(None, IdentificationMethod.UNKNOWN, 0.0)
    assert requester.known_member_id is None


def test_requester_is_normalised_and_kept_on_the_request():
    requester = Requester(" MAVIS-Owner ", "typed", 1)

    assert (requester.member_id, requester.method) == ("mavis-owner", IdentificationMethod.TYPED)
    assert CapabilityRequest("home", "read-state", requester=requester).requester is requester


@pytest.mark.parametrize(
    ("requester", "role"),
    [
        (Requester("mavis-owner", "typed", 1.0), HouseholdRole.OWNER),
        (Requester("mavis-owner", "voice", 0.8), HouseholdRole.OWNER),
        (Requester("mavis-owner", "voice", 0.79), HouseholdRole.GUEST),
        (Requester("mavis-owner", "unknown", 1.0), HouseholdRole.GUEST),
        (Requester("mavis-guest", "typed", 1.0), HouseholdRole.GUEST),
        (Requester("not-in-the-house", "typed", 1.0), HouseholdRole.GUEST),
        (Requester(), HouseholdRole.GUEST),
    ],
)
def test_unknown_or_uncertain_people_are_guests(requester, role):
    assert HOME.role_of(requester) is role


@pytest.mark.parametrize(
    "fields",
    [
        {"member_id": "not an id"},
        {"member_id": ""},
        {"method": "telepathy"},
        {"confidence": 1.01},
        {"confidence": -0.1},
        {"confidence": float("nan")},
        {"confidence": True},
        {"confidence": "1"},
    ],
)
def test_invalid_requesters_are_refused(fields):
    with pytest.raises(InvalidCapabilityRequestError):
        Requester(**fields)


def test_a_request_refuses_anything_that_is_not_a_requester():
    with pytest.raises(InvalidCapabilityRequestError):
        CapabilityRequest("home", "read-state", requester="mavis-owner")
