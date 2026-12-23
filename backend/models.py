import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Boolean, Text, ForeignKey, DateTime
from database import Base

def new_uuid():
    return str(uuid.uuid4())

class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(String, primary_key=True, default=new_uuid)
    name = Column(String, nullable=False)
    slug = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=new_uuid)
    workspace_id = Column(String, ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)  # "owner", "agent", "customer"
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(String, primary_key=True, default=new_uuid)
    workspace_id = Column(String, ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    number = Column(Integer, nullable=False)
    customer_id = Column(String, ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    assignee_id = Column(String, ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=True)
    subject = Column(String, nullable=False)
    category = Column(String, nullable=False)
    priority = Column(String, nullable=False, default="normal")  # "low", "normal", "high"
    status = Column(String, nullable=False, default="open")  # "open", "pending", "resolved", "closed"
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=new_uuid)
    workspace_id = Column(String, ForeignKey("workspaces.id", ondelete="RESTRICT"), index=True, nullable=False)
    ticket_id = Column(String, ForeignKey("tickets.id", ondelete="RESTRICT"), index=True, nullable=False)
    author_id = Column(String, ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    body = Column(Text, nullable=False)
    is_internal = Column(Boolean, nullable=False, default=False)  # True = internal note, False = public reply
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
