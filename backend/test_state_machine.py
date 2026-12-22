import pytest
from state_machine import (
    TicketStatus,
    InvalidStatusTransitionError,
    validate_transition,
)


def test_valid_transitions():
    assert validate_transition("open", "pending") == TicketStatus.PENDING
    assert validate_transition("open", "resolved") == TicketStatus.RESOLVED
    assert validate_transition("pending", "open") == TicketStatus.OPEN
    assert validate_transition("pending", "resolved") == TicketStatus.RESOLVED
    assert validate_transition("resolved", "open") == TicketStatus.OPEN
    assert validate_transition("resolved", "closed") == TicketStatus.CLOSED


def test_refused_transitions():
    # Open বা Pending থেকে সরাসরি Closed করা যাবে না
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("open", "closed")
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("pending", "closed")
    # Resolved থেকে Pending-এ যাওয়া যাবে না
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("resolved", "pending")


def test_closed_is_final():
    for target in ("open", "pending", "resolved"):
        with pytest.raises(InvalidStatusTransitionError):
            validate_transition("closed", target)


def test_unknown_status_raises_error():
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("open", "in_progress")