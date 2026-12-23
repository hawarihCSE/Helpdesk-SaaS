from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from models import Message, Ticket, User

OVERDUE_HOURS = 24


def to_utc(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware in UTC (handles SQLite naive values)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def has_agent_public_reply(db: Session, workspace_id: str, ticket_id: str) -> bool:
    """Return True if an owner or agent has sent a public reply (is_internal=False)."""
    reply = (
        db.query(Message.id)
        .join(User, User.id == Message.author_id)
        .filter(
            Message.workspace_id == workspace_id,
            Message.ticket_id == ticket_id,
            Message.is_internal.is_(False),
            User.role.in_(("owner", "agent")),
        )
        .first()
    )
    return reply is not None


def is_ticket_overdue(
    ticket: Ticket,
    agent_replied: bool,
    now: datetime | None = None,
) -> bool:
    """
    DESK-05: A ticket is Overdue if no agent/owner has sent a public reply
    within 24 hours of ticket creation (compared in UTC).
    Calculated on read — never stored in the database.
    """
    if agent_replied:
        return False
    current_time = to_utc(now) if now is not None else datetime.now(timezone.utc)
    created_time = to_utc(ticket.created_at)
    return (current_time - created_time) >= timedelta(hours=OVERDUE_HOURS)
