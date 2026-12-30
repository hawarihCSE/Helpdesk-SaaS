import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Boolean, Text, ForeignKey, DateTime, Uuid
from database import Base

def new_uuid():
    return str(uuid.uuid4())

class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    name = Column(Text, nullable=False)
    slug = Column(Text, unique=True, index=True, nullable=False)

class User(Base):
    __tablename__ = "users"

    id = Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    workspace_id = Column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    name = Column(Text, nullable=False)
    email = Column(Text, index=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(Text, nullable=False)  # "owner", "agent", "customer"

class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    workspace_id = Column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    number = Column(Integer, nullable=False)
    customer_id = Column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    assignee_id = Column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=True)
    subject = Column(Text, nullable=False)
    category = Column(Text, nullable=True)
    priority = Column(Text, nullable=False, default="normal")  # "low", "normal", "high"
    status = Column(Text, nullable=False, default="open")  # "open", "pending", "resolved", "closed"
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class Message(Base):
    __tablename__ = "messages"

    id = Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    workspace_id = Column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    ticket_id = Column(Uuid(as_uuid=False), ForeignKey("tickets.id", ondelete="RESTRICT"), index=True, nullable=False)
    author_id = Column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    body = Column(Text, nullable=False)
    is_internal = Column(Boolean, nullable=False, default=False)  # True = internal note, False = public reply
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
