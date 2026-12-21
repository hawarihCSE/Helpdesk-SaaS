import pytest
from state_machine import (
    TicketStatus,
    InvalidStatusTransitionError,
    validate_transition,
)


def test_valid_transitions():
    assert validate_transition("open", "in_progress") == TicketStatus.IN_PROGRESS
    assert validate_transition("in_progress", "waiting_on_customer") == TicketStatus.WAITING_ON_CUSTOMER
    assert validate_transition("waiting_on_customer", "resolved") == TicketStatus.RESOLVED
    assert validate_transition("resolved", "closed") == TicketStatus.CLOSED
    assert validate_transition("resolved", "open") == TicketStatus.OPEN


def test_same_status_is_allowed():
    assert validate_transition("open", "open") == TicketStatus.OPEN


def test_closed_ticket_cannot_transition():
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("closed", "open")
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("closed", "in_progress")


def test_invalid_transition_in_progress_to_open():
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("in_progress", "open")


def test_unknown_status_raises_error():
    with pytest.raises(InvalidStatusTransitionError):
        validate_transition("open", "archived")