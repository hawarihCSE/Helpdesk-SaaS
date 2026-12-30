import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = "sqlite:///./test_desk04.db"

from database import Base, engine, SessionLocal  # noqa: E402
from main import app  # noqa: E402
from models import Ticket  # noqa: E402


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


def test_base12_end_to_end_main_flow(client):
    """
    BASE-12 end-to-end flow:
    1. Company owner signs up (creates workspace + slug).
    2. Owner adds an agent.
    3. Customer signs up on /api/v1/portal/{slug}/signup.
    4. Customer has an open ticket (older than 24h -> starts Overdue).
    5. Agent adds an internal note (ticket stays Overdue).
    6. Agent adds a public reply (ticket is no longer Overdue).
    7. Agent sees BOTH the note and the reply in order.
    8. Customer sees ONLY the public reply and NEVER the internal note.
    """
    # 1. Owner signs up
    signup_res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "DhakaNet",
            "slug": "dhakanet",
            "name": "Hawarih Owner",
            "email": "owner@dhakanet.example.com",
            "password": "password123",
        },
    )
    assert signup_res.status_code == 201
    owner_token = signup_res.json()["data"]["token"]
    workspace_id = signup_res.json()["data"]["workspace"]["id"]

    # 2. Owner adds an agent
    agent_res = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Rafid Agent",
            "email": "rafid@dhakanet.example.com",
            "password": "password123",
        },
    )
    assert agent_res.status_code == 201
    agent_login = client.post(
        "/api/v1/auth/login",
        json={"email": "rafid@dhakanet.example.com", "password": "password123"},
    )
    assert agent_login.status_code == 200
    agent_token = agent_login.json()["data"]["token"]

    # 3. Customer signs up via portal slug
    cust_signup = client.post(
        "/api/v1/portal/dhakanet/signup",
        json={
            "name": "Nusrat",
            "email": "nusrat@dhakanet.example.com",
            "password": "password123",
        },
    )
    assert cust_signup.status_code == 201
    customer_token = cust_signup.json()["data"]["token"]
    customer_id = cust_signup.json()["data"]["user"]["id"]

    # 4. Customer ticket exists (opened 26 hours ago, no agent reply yet)
    db = SessionLocal()
    try:
        ticket = Ticket(
            workspace_id=workspace_id,
            number=1042,
            customer_id=customer_id,
            subject="Internet down since 9 pm",
            category="Connection",
            priority="high",
            status="open",
            created_at=datetime.now(timezone.utc) - timedelta(hours=26),
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        ticket_id = ticket.id
    finally:
        db.close()

    # Check agent sees ticket as Overdue
    t_before = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert t_before.status_code == 200
    assert t_before.json()["data"]["is_overdue"] is True

    # 5. Agent adds an internal note
    note_res = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "INTERNAL: router is very old. Offer upgrade.", "is_internal": True},
    )
    assert note_res.status_code == 201

    # Internal note must NOT clear Overdue
    t_after_note = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert t_after_note.json()["data"]["is_overdue"] is True

    # 6. Agent adds a public reply
    reply_res = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "A technician will visit tomorrow at 11 AM.", "is_internal": False},
    )
    assert reply_res.status_code == 201

    # Public reply MUST clear Overdue
    t_after_reply = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert t_after_reply.json()["data"]["is_overdue"] is False

    # 7. Agent sees both messages in order
    agent_msgs = client.get(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert agent_msgs.status_code == 200
    agent_data = agent_msgs.json()["data"]
    assert len(agent_data) == 2
    assert agent_data[0]["is_internal"] is True
    assert agent_data[1]["is_internal"] is False

    # 8. Customer sees ONLY the public reply — NEVER the internal note
    cust_msgs = client.get(
        f"/api/v1/portal/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert cust_msgs.status_code == 200
    cust_data = cust_msgs.json()["data"]
    assert len(cust_data) == 1
    assert cust_data[0]["body"] == "A technician will visit tomorrow at 11 AM."
    assert cust_data[0]["is_internal"] is False
    assert "INTERNAL: router is very old" not in cust_msgs.text
