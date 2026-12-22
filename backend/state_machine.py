from enum import Enum


class TicketStatus(str, Enum):
    OPEN = "open"
    PENDING = "pending"
    RESOLVED = "resolved"
    CLOSED = "closed"


ALLOWED_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.OPEN: {
        TicketStatus.PENDING,
        TicketStatus.RESOLVED,
    },
    TicketStatus.PENDING: {
        TicketStatus.OPEN,
        TicketStatus.RESOLVED,
    },
    TicketStatus.RESOLVED: {
        TicketStatus.OPEN,
        TicketStatus.CLOSED,
    },
    TicketStatus.CLOSED: set(),
}


class InvalidStatusTransitionError(ValueError):
    pass


def validate_transition(current_status: str, new_status: str) -> TicketStatus:
    try:
        current = TicketStatus(current_status)
        target = TicketStatus(new_status)
    except ValueError as exc:
        raise InvalidStatusTransitionError(f"Invalid ticket status: {exc}") from exc

    if current == target:
        return target

    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStatusTransitionError(
            f"Cannot transition ticket from '{current.value}' to '{target.value}'"
        )
    return target