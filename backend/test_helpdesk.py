"""Integration & security tests for Team Delta Helpdesk (BASE-04, BASE-05, DESK-02, DESK-04, DESK-05, BASE-12)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app
from models import Ticket


@pytest.fixture()
def test_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _setup_workspace(client: TestClient, slug: str, owner_email: str):
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": f"Company {slug}",
            "slug": slug,
            "name": f"Owner {slug}",
            "email": owner_email,
            "password": "test-password",
        },
    )
    assert res.status_code == 201
    data = res.json()["data"]
    return data["token"], data["user"], data["workspace"]


def _signup_customer(client: TestClient, slug: str, name: str, email: str):
    res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={"name": name, "email": email, "password": "test-password"},
    )
    assert res.status_code == 201
    data = res.json()["data"]
    return data["token"], data["user"]


def test_cross_workspace_returns_404(test_env):
    """BASE-04: A user from Company B gets 404 for Company A's records."""
    client, _ = test_env
    owner_a_token, _, _ = _setup_workspace(client, "comp-a", "a@test.demo")
    owner_b_token, _, _ = _setup_workspace(client, "comp-b", "b@test.demo")
    cust_a_token, cust_a = _signup_customer(client, "comp-a", "Alice", "alice@test.demo")

    ticket_res = client.post(
        "/api/v1/tickets",
        headers=_auth(cust_a_token),
        json={
            "subject": "Private issue",
            "description": "Only Company A should see this",
            "category": "Billing",
            "priority": "high",
        },
    )
    assert ticket_res.status_code == 201
    ticket_id = ticket_res.json()["data"]["id"]

    # Company B cannot read ticket, messages, user, or assign/status-change Company A's ticket
    assert client.get(f"/api/v1/tickets/{ticket_id}", headers=_auth(owner_b_token)).status_code == 404
    assert client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=_auth(owner_b_token)).status_code == 404
    assert client.get(f"/api/v1/users/{cust_a['id']}", headers=_auth(owner_b_token)).status_code == 404
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            headers=_auth(owner_b_token),
            json={"status": "resolved"},
        ).status_code
        == 404
    )
    # Company A can read its own ticket
    assert client.get(f"/api/v1/tickets/{ticket_id}", headers=_auth(owner_a_token)).status_code == 200


def test_rbac_and_customer_ticket_isolation(test_env):
    """BASE-05: Customer gets 403 on agent actions and 404 on another customer's ticket."""
    client, _ = test_env
    owner_token, owner, _ = _setup_workspace(client, "dhaka-net", "owner@test.demo")
    c1_token, _ = _signup_customer(client, "dhaka-net", "Nusrat", "nusrat@test.demo")
    c2_token, _ = _signup_customer(client, "dhaka-net", "Imran", "imran@test.demo")

    t1 = client.post(
        "/api/v1/tickets",
        headers=_auth(c1_token),
        json={"subject": "Nusrat issue", "description": "Details", "priority": "normal"},
    ).json()["data"]

    # Another customer gets 404
    assert client.get(f"/api/v1/tickets/{t1['id']}", headers=_auth(c2_token)).status_code == 404
    assert (
        client.get(f"/api/v1/portal/tickets/{t1['id']}/messages", headers=_auth(c2_token)).status_code
        == 404
    )

    # Customer calling owner/agent endpoints gets 403
    assert (
        client.patch(
            f"/api/v1/tickets/{t1['id']}/assign",
            headers=_auth(c1_token),
            json={"assignee_id": owner["id"]},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/tickets/{t1['id']}/status",
            headers=_auth(c1_token),
            json={"status": "resolved"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/agents",
            headers=_auth(c1_token),
            json={"name": "Rogue", "email": "rogue@test.demo", "password": "test-password"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tickets/{t1['id']}/messages",
            headers=_auth(c1_token),
            json={"body": "Fake note", "is_internal": True},
        ).status_code
        == 403
    )

    # Regular agent cannot add another agent (owner only -> 403)
    agent_res = client.post(
        "/api/v1/agents",
        headers=_auth(owner_token),
        json={"name": "Agent One", "email": "agent1@test.demo", "password": "test-password"},
    )
    assert agent_res.status_code == 201
    agent_token = client.post(
        "/api/v1/auth/login",
        json={"email": "agent1@test.demo", "password": "test-password"},
    ).json()["data"]["token"]
    assert (
        client.post(
            "/api/v1/agents",
            headers=_auth(agent_token),
            json={"name": "Agent Two", "email": "agent2@test.demo", "password": "test-password"},
        ).status_code
        == 403
    )


def test_overdue_flag_computed_on_read(test_env):
    """DESK-05: >24h with no public agent reply -> Overdue; internal note does not clear; reply clears."""
    client, SessionLocal = test_env
    owner_token, _, _ = _setup_workspace(client, "isp-demo", "owner@isp.demo")
    cust_token, _ = _signup_customer(client, "isp-demo", "Tariq", "tariq@isp.demo")

    t = client.post(
        "/api/v1/tickets",
        headers=_auth(cust_token),
        json={"subject": "No connection", "description": "Red light", "priority": "high"},
    ).json()["data"]

    # Backdate created_at by 26 hours in UTC
    db = SessionLocal()
    try:
        db_ticket = db.query(Ticket).filter(Ticket.id == t["id"]).first()
        db_ticket.created_at = datetime.now(timezone.utc) - timedelta(hours=26)
        db.commit()
    finally:
        db.close()

    # Overdue before any agent reply
    listed = client.get("/api/v1/tickets?view=overdue", headers=_auth(owner_token)).json()["data"]
    assert [row["id"] for row in listed] == [t["id"]]
    assert listed[0]["is_overdue"] is True

    # Adding an INTERNAL NOTE must NOT clear Overdue
    note_res = client.post(
        f"/api/v1/tickets/{t['id']}/messages",
        headers=_auth(owner_token),
        json={"body": "Checking fiber line", "is_internal": True},
    )
    assert note_res.status_code == 201
    after_note = client.get(f"/api/v1/tickets/{t['id']}", headers=_auth(owner_token)).json()["data"]
    assert after_note["is_overdue"] is True

    # Adding a PUBLIC AGENT REPLY clears Overdue
    reply_res = client.post(
        f"/api/v1/tickets/{t['id']}/messages",
        headers=_auth(owner_token),
        json={"body": "A technician will arrive at 11 AM.", "is_internal": False},
    )
    assert reply_res.status_code == 201
    after_reply = client.get(f"/api/v1/tickets/{t['id']}", headers=_auth(owner_token)).json()["data"]
    assert after_reply["is_overdue"] is False


def test_end_to_end_main_flow_and_privacy(test_env):
    """BASE-12 + DESK-02 + DESK-04: Full ticket lifecycle and customer never sees internal notes."""
    client, _ = test_env
    owner_token, _, _ = _setup_workspace(client, "dhakanet", "owner@dhakanet.demo")

    # Owner creates an agent
    agent = client.post(
        "/api/v1/agents",
        headers=_auth(owner_token),
        json={"name": "Rafid", "email": "rafid@dhakanet.demo", "password": "test-password"},
    ).json()["data"]
    agent_token = client.post(
        "/api/v1/auth/login",
        json={"email": "rafid@dhakanet.demo", "password": "test-password"},
    ).json()["data"]["token"]

    # Customer signs up on portal and opens a ticket
    cust_token, _ = _signup_customer(client, "dhakanet", "Nusrat", "nusrat@dhakanet.demo")
    ticket = client.post(
        "/api/v1/tickets",
        headers=_auth(cust_token),
        json={
            "subject": "Internet down since 9 pm",
            "description": "Router light is red.",
            "category": "Connection",
            "priority": "high",
        },
    ).json()["data"]
    assert ticket["status"] == "open"

    # Owner assigns ticket to agent
    assign_res = client.patch(
        f"/api/v1/tickets/{ticket['id']}/assign",
        headers=_auth(owner_token),
        json={"assignee_id": agent["id"]},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["data"]["assignee_id"] == agent["id"]

    # Agent adds an internal note and a public reply
    secret_note = "Note: router is very old. Offer upgrade plan."
    public_reply = "A technician comes tomorrow at 11."
    assert (
        client.post(
            f"/api/v1/tickets/{ticket['id']}/messages",
            headers=_auth(agent_token),
            json={"body": secret_note, "is_internal": True},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/tickets/{ticket['id']}/messages",
            headers=_auth(agent_token),
            json={"body": public_reply, "is_internal": False},
        ).status_code
        == 201
    )

    # Agent sees BOTH note and reply
    agent_msgs = client.get(
        f"/api/v1/tickets/{ticket['id']}/messages", headers=_auth(agent_token)
    ).json()["data"]
    assert len(agent_msgs) == 2

    # Customer sees ONLY the public reply — on BOTH message endpoints!
    for path in (
        f"/api/v1/tickets/{ticket['id']}/messages",
        f"/api/v1/portal/tickets/{ticket['id']}/messages",
    ):
        cust_msgs = client.get(path, headers=_auth(cust_token)).json()["data"]
        assert len(cust_msgs) == 1
        assert cust_msgs[0]["body"] == public_reply
        assert cust_msgs[0]["is_internal"] is False
        assert secret_note not in str(cust_msgs)

    # Pending -> customer reply automatically reopens to Open
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket['id']}/status",
            headers=_auth(agent_token),
            json={"status": "pending"},
        ).status_code
        == 200
    )
    cust_reply = client.post(
        f"/api/v1/portal/tickets/{ticket['id']}/messages",
        headers=_auth(cust_token),
        json={"body": "Tomorrow at 11 works for me!"},
    )
    assert cust_reply.status_code == 201
    assert cust_reply.json()["data"]["ticket_status"] == "open"

    # Agent resolves and closes ticket
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket['id']}/status",
            headers=_auth(agent_token),
            json={"status": "resolved"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket['id']}/status",
            headers=_auth(agent_token),
            json={"status": "closed"},
        ).status_code
        == 200
    )

    # Closed -> Open MUST be refused by server (DESK-02)
    reopen_res = client.patch(
        f"/api/v1/tickets/{ticket['id']}/status",
        headers=_auth(agent_token),
        json={"status": "open"},
    )
    assert reopen_res.status_code == 400
    assert reopen_res.json()["data"] is None
    assert "closed" in reopen_res.json()["error"].lower()


def test_desk_08_auto_close_resolved_after_3_days(test_env):
    """DESK-08: Resolved tickets close after 3 days with no customer reply, scoped per workspace."""
    client, SessionLocal = test_env
    owner_a_token, _, _ = _setup_workspace(client, "ws-a", "a@desk08.demo")
    cust_a_token, _ = _signup_customer(client, "ws-a", "Nusrat", "nusrat@desk08.demo")

    owner_b_token, _, _ = _setup_workspace(client, "ws-b", "b@desk08.demo")
    cust_b_token, _ = _signup_customer(client, "ws-b", "Imran", "imran@desk08.demo")

    def open_and_resolve(cust_token: str, owner_token: str, subject: str) -> str:
        t = client.post(
            "/api/v1/tickets",
            headers=_auth(cust_token),
            json={"subject": subject, "description": "desc", "priority": "normal"},
        ).json()["data"]
        res = client.patch(
            f"/api/v1/tickets/{t['id']}/status",
            headers=_auth(owner_token),
            json={"status": "resolved"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["resolved_at"] is not None
        return t["id"]

    fresh_old_created = open_and_resolve(cust_a_token, owner_a_token, "Old created, just resolved")
    two_days_id = open_and_resolve(cust_a_token, owner_a_token, "Resolved 2 days ago")
    stale_id = open_and_resolve(cust_a_token, owner_a_token, "Resolved 4 days ago")
    other_ws_stale_id = open_and_resolve(cust_b_token, owner_b_token, "Company B stale")

    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        t1 = db.query(Ticket).filter(Ticket.id == fresh_old_created).first()
        t1.created_at = now - timedelta(days=5)
        t1.resolved_at = now - timedelta(minutes=10)

        t2 = db.query(Ticket).filter(Ticket.id == two_days_id).first()
        t2.resolved_at = now - timedelta(days=2)

        t3 = db.query(Ticket).filter(Ticket.id == stale_id).first()
        t3.resolved_at = now - timedelta(days=4)

        tb = db.query(Ticket).filter(Ticket.id == other_ws_stale_id).first()
        tb.resolved_at = now - timedelta(days=4)
        db.commit()
    finally:
        db.close()

    # Trigger read in Company A
    tickets_a = {
        row["id"]: row
        for row in client.get("/api/v1/tickets?view=all", headers=_auth(owner_a_token)).json()["data"]
    }
    assert tickets_a[fresh_old_created]["status"] == "resolved"
    assert tickets_a[two_days_id]["status"] == "resolved"
    assert tickets_a[stale_id]["status"] == "closed"
    assert tickets_a[stale_id]["resolved_at"] is None

    # Closed ticket cannot be reopened (DESK-02)
    assert (
        client.patch(
            f"/api/v1/tickets/{stale_id}/status",
            headers=_auth(owner_a_token),
            json={"status": "open"},
        ).status_code
        == 400
    )

    # Reading Company A must NOT mutate Company B's ticket in the DB (BASE-04)
    db = SessionLocal()
    try:
        tb_check = db.query(Ticket).filter(Ticket.id == other_ws_stale_id).first()
        assert tb_check.status == "resolved"
    finally:
        db.close()

    # Now Company B reads its own tickets -> its stale ticket closes
    b_ticket = client.get(
        f"/api/v1/tickets/{other_ws_stale_id}", headers=_auth(owner_b_token)
    ).json()["data"]
    assert b_ticket["status"] == "closed"


def test_desk_09_saved_replies(test_env):
    """DESK-09: Saved replies are agent-only, workspace-isolated, and unchanged after editing/sending."""
    client, _ = test_env
    owner_a_token, _, _ = _setup_workspace(client, "sr-a", "a@sr.demo")
    cust_a_token, _ = _signup_customer(client, "sr-a", "Nusrat", "nusrat@sr.demo")
    owner_b_token, _, _ = _setup_workspace(client, "sr-b", "b@sr.demo")

    # Customers get 403 on all saved-reply actions
    assert client.get("/api/v1/saved-replies", headers=_auth(cust_a_token)).status_code == 403
    assert (
        client.post(
            "/api/v1/saved-replies",
            headers=_auth(cust_a_token),
            json={"title": "Nope", "body": "Forbidden"},
        ).status_code
        == 403
    )

    # Company A creates a saved reply
    created = client.post(
        "/api/v1/saved-replies",
        headers=_auth(owner_a_token),
        json={
            "title": "Router restart",
            "body": "Please turn off your router for 30 seconds and plug it back in.",
        },
    )
    assert created.status_code == 201
    sr_id = created.json()["data"]["id"]

    # Company B cannot see or delete Company A's saved reply
    assert client.get("/api/v1/saved-replies", headers=_auth(owner_b_token)).json()["data"] == []
    assert (
        client.delete(f"/api/v1/saved-replies/{sr_id}", headers=_auth(owner_b_token)).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/saved-replies/{sr_id}", headers=_auth(cust_a_token)).status_code
        == 403
    )

    # Agent edits the copied text when replying; original saved reply stays untouched
    ticket = client.post(
        "/api/v1/tickets",
        headers=_auth(cust_a_token),
        json={"subject": "Slow Wi-Fi", "description": "Very slow", "priority": "normal"},
    ).json()["data"]
    edited_text = created.json()["data"]["body"] + " Let us know if the red light stays on."
    msg_res = client.post(
        f"/api/v1/tickets/{ticket['id']}/messages",
        headers=_auth(owner_a_token),
        json={"body": edited_text, "is_internal": False},
    )
    assert msg_res.status_code == 201
    list_a = client.get("/api/v1/saved-replies", headers=_auth(owner_a_token)).json()["data"]
    assert list_a[0]["body"] == "Please turn off your router for 30 seconds and plug it back in."

    # Company A can delete its own saved reply
    assert (
        client.delete(f"/api/v1/saved-replies/{sr_id}", headers=_auth(owner_a_token)).status_code
        == 200
    )
    assert client.get("/api/v1/saved-replies", headers=_auth(owner_a_token)).json()["data"] == []


def test_desk_10_ticket_rating(test_env):
    """DESK-10: Customer rates own ticket 1-5 stars after Resolved; one rating per ticket."""
    client, _ = test_env
    owner_token, _, _ = _setup_workspace(client, "rate-a", "owner@rate.demo")
    c1_token, _ = _signup_customer(client, "rate-a", "Nusrat", "nusrat@rate.demo")
    c2_token, _ = _signup_customer(client, "rate-a", "Imran", "imran@rate.demo")
    _, _, _ = _setup_workspace(client, "rate-b", "other@rate.demo")
    other_cust_token, _ = _signup_customer(client, "rate-b", "Zoya", "zoya@rate.demo")

    ticket = client.post(
        "/api/v1/tickets",
        headers=_auth(c1_token),
        json={"subject": "Router issue", "description": "Red light", "priority": "normal"},
    ).json()["data"]

    # Cannot rate an Open ticket
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket['id']}/rating",
            headers=_auth(c1_token),
            json={"stars": 5, "comment": "Great"},
        ).status_code
        == 400
    )

    # Resolve the ticket
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket['id']}/status",
            headers=_auth(owner_token),
            json={"status": "resolved"},
        ).status_code
        == 200
    )

    # Agent cannot rate (403)
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket['id']}/rating",
            headers=_auth(owner_token),
            json={"stars": 5},
        ).status_code
        == 403
    )

    # Another customer or another workspace gets 404
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket['id']}/rating",
            headers=_auth(c2_token),
            json={"stars": 4},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket['id']}/rating",
            headers=_auth(other_cust_token),
            json={"stars": 4},
        ).status_code
        == 404
    )

    # Invalid star count refused (400)
    for bad_stars in (0, 6):
        assert (
            client.post(
                f"/api/v1/portal/tickets/{ticket['id']}/rating",
                headers=_auth(c1_token),
                json={"stars": bad_stars},
            ).status_code
            == 400
        )

    # Valid rating succeeds (201) and appears on ticket reads
    rate_res = client.post(
        f"/api/v1/portal/tickets/{ticket['id']}/rating",
        headers=_auth(c1_token),
        json={"stars": 5, "comment": "Fixed quickly!"},
    )
    assert rate_res.status_code == 201
    fetched = client.get(f"/api/v1/tickets/{ticket['id']}", headers=_auth(owner_token)).json()["data"]
    assert fetched["rating"]["stars"] == 5
    assert fetched["rating"]["comment"] == "Fixed quickly!"

    # Duplicate rating refused (400)
    assert (
        client.post(
            f"/api/v1/portal/tickets/{ticket['id']}/rating",
            headers=_auth(c1_token),
            json={"stars": 3},
        ).status_code
        == 400
    )
