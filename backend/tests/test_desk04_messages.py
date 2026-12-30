import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is on sys.path for imports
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


def setup_workspace(client: TestClient, company_name: str, slug: str, owner_email: str):
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company_name,
            "slug": slug,
            "name": f"{company_name} Owner",
            "email": owner_email,
            "password": "password123",
        },
    )
    assert res.status_code == 201
    data = res.json()["data"]
    return data["token"], data["user"], data["workspace"]


def create_agent(client: TestClient, owner_token: str, name: str, email: str):
    res = client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": name, "email": email, "password": "password123"},
    )
    assert res.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200
    return login.json()["data"]["token"], res.json()["data"]


def create_customer(client: TestClient, slug: str, name: str, email: str):
    res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={"name": name, "email": email, "password": "password123"},
    )
    assert res.status_code == 201
    data = res.json()["data"]
    return data["token"], data["user"]


def seed_ticket(workspace_id: str, customer_id: str, number: int = 1001, subject: str = "Internet down"):
    db = SessionLocal()
    try:
        ticket = Ticket(
            workspace_id=workspace_id,
            number=number,
            customer_id=customer_id,
            subject=subject,
            category="Connection",
            priority="high",
            status="open",
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return ticket.id
    finally:
        db.close()


def test_agent_can_post_reply_and_internal_note_and_list_both_in_order(client):
    owner_token, _, ws = setup_workspace(client, "DhakaNet", "dhakanet", "owner@dhakanet.example.com")
    agent_token, _ = create_agent(client, owner_token, "Rafid Agent", "agent@dhakanet.example.com")
    _, customer = create_customer(client, "dhakanet", "Nusrat", "nusrat@dhakanet.example.com")
    ticket_id = seed_ticket(ws["id"], customer["id"])

    r1 = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "Internal note: router is very old.", "is_internal": True},
    )
    assert r1.status_code == 201
    assert r1.json()["data"]["is_internal"] is True

    r2 = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "A technician comes tomorrow at 11.", "is_internal": False},
    )
    assert r2.status_code == 201
    assert r2.json()["data"]["is_internal"] is False

    list_res = client.get(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert list_res.status_code == 200
    messages = list_res.json()["data"]
    assert len(messages) == 2
    assert messages[0]["body"] == "Internal note: router is very old."
    assert messages[0]["is_internal"] is True
    assert messages[1]["body"] == "A technician comes tomorrow at 11."
    assert messages[1]["is_internal"] is False


def test_customer_api_never_returns_internal_notes(client):
    owner_token, _, ws = setup_workspace(client, "DhakaNet", "dhakanet", "owner@dhakanet.example.com")
    agent_token, _ = create_agent(client, owner_token, "Rafid Agent", "agent@dhakanet.example.com")
    customer_token, customer = create_customer(client, "dhakanet", "Nusrat", "nusrat@dhakanet.example.com")
    ticket_id = seed_ticket(ws["id"], customer["id"])

    # Agent posts an internal note and a public reply
    client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "SECRET INTERNAL NOTE", "is_internal": True},
    )
    client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {agent_token}"},
        json={"body": "We are checking your line.", "is_internal": False},
    )

    res = client.get(
        f"/api/v1/portal/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert res.status_code == 200
    messages = res.json()["data"]
    assert len(messages) == 1
    assert messages[0]["body"] == "We are checking your line."
    assert messages[0]["is_internal"] is False
    assert "SECRET INTERNAL NOTE" not in res.text


def test_customer_cannot_call_agent_messages_endpoint_returns_403(client):
    owner_token, _, ws = setup_workspace(client, "DhakaNet", "dhakanet", "owner@dhakanet.example.com")
    customer_token, customer = create_customer(client, "dhakanet", "Nusrat", "nusrat@dhakanet.example.com")
    ticket_id = seed_ticket(ws["id"], customer["id"])

    get_res = client.get(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert get_res.status_code == 403

    post_res = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_token}"},
        json={"body": "Trying to post as agent", "is_internal": True},
    )
    assert post_res.status_code == 403


def test_customer_cannot_access_another_customers_ticket_returns_404(client):
    _, _, ws = setup_workspace(client, "DhakaNet", "dhakanet", "owner@dhakanet.example.com")
    _, customer_a = create_customer(client, "dhakanet", "Alice", "alice@dhakanet.example.com")
    customer_b_token, _ = create_customer(client, "dhakanet", "Bob", "bob@dhakanet.example.com")
    ticket_id = seed_ticket(ws["id"], customer_a["id"])

    get_res = client.get(
        f"/api/v1/portal/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_b_token}"},
    )
    assert get_res.status_code == 404

    post_res = client.post(
        f"/api/v1/portal/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_b_token}"},
        json={"body": "Snooping!"},
    )
    assert post_res.status_code == 404


def test_other_workspace_user_gets_404_for_ticket_messages(client):
    owner_a_token, _, ws_a = setup_workspace(client, "AlphaNet", "alphanet", "owner@alpha.example.com")
    owner_b_token, _, _ = setup_workspace(client, "BetaNet", "betanet", "owner@beta.example.com")
    _, customer_a = create_customer(client, "alphanet", "Alice", "alice@alpha.example.com")
    ticket_id = seed_ticket(ws_a["id"], customer_a["id"])

    # Owner A can post
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/messages",
            headers={"Authorization": f"Bearer {owner_a_token}"},
            json={"body": "Hello Alice", "is_internal": False},
        ).status_code
        == 201
    )

    # Owner B gets 404 on both GET and POST
    assert (
        client.get(
            f"/api/v1/tickets/{ticket_id}/messages",
            headers={"Authorization": f"Bearer {owner_b_token}"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/messages",
            headers={"Authorization": f"Bearer {owner_b_token}"},
            json={"body": "Cross-tenant write", "is_internal": False},
        ).status_code
        == 404
    )


def test_customer_reply_forces_is_internal_false(client):
    _, _, ws = setup_workspace(client, "DhakaNet", "dhakanet", "owner@dhakanet.example.com")
    customer_token, customer = create_customer(client, "dhakanet", "Nusrat", "nusrat@dhakanet.example.com")
    ticket_id = seed_ticket(ws["id"], customer["id"])

    res = client.post(
        f"/api/v1/portal/tickets/{ticket_id}/messages",
        headers={"Authorization": f"Bearer {customer_token}"},
        json={"body": "My router is still blinking red.", "is_internal": True},
    )
    assert res.status_code == 201
    assert res.json()["data"]["is_internal"] is False
