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


def setup_actor_env(client: TestClient, slug: str = "dhakanet"):
    owner_res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": slug.title(),
            "slug": slug,
            "name": "Owner User",
            "email": f"owner@{slug}.example.com",
            "password": "password123",
        },
    )
    assert owner_res.status_code == 201
    owner_token = owner_res.json()["data"]["token"]
    workspace_id = owner_res.json()["data"]["workspace"]["id"]

    agent_res = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Agent User",
            "email": f"agent@{slug}.example.com",
            "password": "password123",
        },
    )
    assert agent_res.status_code == 201
    agent_login = client.post(
        "/api/v1/auth/login",
        json={"email": f"agent@{slug}.example.com", "password": "password123"},
    )
    agent_token = agent_login.json()["data"]["token"]

    cust_res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={
            "name": "Customer User",
            "email": f"customer@{slug}.example.com",
            "password": "password123",
        },
    )
    assert cust_res.status_code == 201
    cust_token = cust_res.json()["data"]["token"]
    cust_id = cust_res.json()["data"]["user"]["id"]

    return owner_token, agent_token, cust_token, workspace_id, cust_id


def seed_ticket_with_age(workspace_id: str, customer_id: str, hours_ago: float, number: int = 1001):
    db = SessionLocal()
    try:
        ticket = Ticket(
            workspace_id=workspace_id,
            number=number,
            customer_id=customer_id,
            subject=f"Ticket #{number}",
            category="Connection",
            priority="normal",
            status="open",
            created_at=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return ticket.id
    finally:
        db.close()


def test_ticket_under_24h_is_not_overdue(client):
    _, agent_token, _, ws_id, cust_id = setup_actor_env(client)
    ticket_id = seed_ticket_with_age(ws_id, cust_id, hours_ago=23.5)

    res = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res.status_code == 200
    assert res.json()["data"]["is_overdue"] is False


def test_ticket_over_24h_without_agent_reply_is_overdue(client):
    _, agent_token, _, ws_id, cust_id = setup_actor_env(client)
    ticket_id = seed_ticket_with_age(ws_id, cust_id, hours_ago=25.0)

    list_res = client.get(
        "/api/v1/tickets",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["data"][0]["is_overdue"] is True


def test_internal_note_and_customer_reply_do_not_clear_overdue(client):
    _, agent_token, cust_token, ws_id, cust_id = setup_actor_env(client)
    ticket_id = seed_ticket_with_age(ws_id, cust_id, hours_ago=26.0)

    # Agent adds internal note only
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/messages",
            headers={"Authorization": f"Bearer {agent_token}"},
            json={"body": "Checking with network team.", "is_internal": True},
        ).status_code
        == 201
    )
    # Customer sends a follow-up reply
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket_id}/messages",
            headers={"Authorization": f"Bearer {cust_token}"},
            json={"body": "Any update?"},
        ).status_code
        == 201
    )

    res = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res.status_code == 200
    assert res.json()["data"]["is_overdue"] is True


def test_agent_public_reply_clears_overdue(client):
    _, agent_token, _, ws_id, cust_id = setup_actor_env(client)
    ticket_id = seed_ticket_with_age(ws_id, cust_id, hours_ago=30.0)

    # Initially overdue
    before = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert before.json()["data"]["is_overdue"] is True

    # Agent sends public reply
    reply = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "We have reset your port. Please restart your router.", "is_internal": False},
    )
    assert reply.status_code == 201

    # No longer overdue
    after = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert after.json()["data"]["is_overdue"] is False


def test_customer_forbidden_and_other_workspace_404_on_agent_ticket_list(client):
    _, _, cust_token, ws_a, cust_a = setup_actor_env(client, slug="alphanet")
    owner_b_token, _, _, _, _ = setup_actor_env(client, slug="betanet")
    ticket_id = seed_ticket_with_age(ws_a, cust_a, hours_ago=25.0)

    assert (
        client.get(
            "/api/v1/tickets",
            headers={"Authorization": f"Bearer {cust_token}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {owner_b_token}"},
        ).status_code
        == 404
    )
