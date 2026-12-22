import uuid
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_desk_02_and_desk_03_flow():
    uid = uuid.uuid4().hex[:6]
    slug = f"dhakanet-{uid}"

    # ১. Owner সাইনআপ (Workspace তৈরি)
    owner_res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": f"DhakaNet {uid}",
            "slug": slug,
            "name": "Owner One",
            "email": f"owner_{uid}@test.com",
            "password": "password123",
        },
    )
    assert owner_res.status_code in (200, 201)
    owner_token = owner_res.json()["data"]["token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # ২. Owner একজন Agent তৈরি করবে
    agent_res = client.post(
        "/api/v1/agents",
        headers=owner_headers,
        json={
            "name": "Agent One",
            "email": f"agent_{uid}@test.com",
            "password": "password123",
        },
    )
    assert agent_res.status_code in (200, 201)
    agent_id = agent_res.json()["data"]["id"]

    # ৩. Customer পোর্টালে সাইনআপ করবে
    cust_res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={
            "name": "Customer One",
            "email": f"cust_{uid}@test.com",
            "password": "password123",
        },
    )
    assert cust_res.status_code in (200, 201)
    cust_token = cust_res.json()["data"]["token"]
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    # ৪. Customer টিকেট খুলবে
    ticket_res = client.post(
        "/api/v1/tickets",
        headers=cust_headers,
        json={
            "subject": "Internet down",
            "description": "Router red light blinking",
            "category": "Connection",
            "priority": "high",
        },
    )
    assert ticket_res.status_code == 201
    ticket = ticket_res.json()["data"]
    ticket_id = ticket["id"]
    assert ticket["number"] == 1
    assert ticket["status"] == "open"

    # ৫. DESK-03: Customer অ্যাসাইন করার চেষ্টা করলে 403 আসবে
    bad_assign = client.patch(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=cust_headers,
        json={"assignee_id": agent_id},
    )
    assert bad_assign.status_code == 403

    # ৬. DESK-03: Owner টিকেটটি Agent-কে অ্যাসাইন করবে
    good_assign = client.patch(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=owner_headers,
        json={"assignee_id": agent_id},
    )
    assert good_assign.status_code == 200
    assert good_assign.json()["data"]["assignee_id"] == agent_id

    # ৭. DESK-02: Open -> Closed নিষিদ্ধ (400), Open -> Resolved -> Closed বৈধ
    bad_status = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=owner_headers,
        json={"status": "closed"},
    )
    assert bad_status.status_code == 400

    res_status = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=owner_headers,
        json={"status": "resolved"},
    )
    assert res_status.status_code == 200

    closed_status = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=owner_headers,
        json={"status": "closed"},
    )
    assert closed_status.status_code == 200

    # Closed -> Open নিষিদ্ধ (400)
    reopen_closed = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=owner_headers,
        json={"status": "open"},
    )
    assert reopen_closed.status_code == 400


def test_desk_06_agent_lists_and_customer_isolation():
    uid = uuid.uuid4().hex[:6]
    slug = f"listco-{uid}"

    # Owner সাইনআপ
    owner_res = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": f"ListCo {uid}",
            "slug": slug,
            "name": "Owner",
            "email": f"owner_{uid}@test.com",
            "password": "password123",
        },
    )
    owner_token = owner_res.json()["data"]["token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # Agent তৈরি ও লগইন
    agent_res = client.post(
        "/api/v1/agents",
        headers=owner_headers,
        json={
            "name": "Agent A",
            "email": f"agenta_{uid}@test.com",
            "password": "password123",
        },
    )
    agent_id = agent_res.json()["data"]["id"]
    agent_login = client.post(
        "/api/v1/auth/login",
        json={"email": f"agenta_{uid}@test.com", "password": "password123"},
    )
    agent_headers = {"Authorization": f"Bearer {agent_login.json()['data']['token']}"}

    # দুইজন Customer সাইনআপ
    c1_res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={"name": "C1", "email": f"c1_{uid}@test.com", "password": "password123"},
    )
    c1_headers = {"Authorization": f"Bearer {c1_res.json()['data']['token']}"}

    c2_res = client.post(
        f"/api/v1/portal/{slug}/signup",
        json={"name": "C2", "email": f"c2_{uid}@test.com", "password": "password123"},
    )
    c2_headers = {"Authorization": f"Bearer {c2_res.json()['data']['token']}"}

    # C1 দুটি টিকেট খুলবে: t1 (assigned + pending), t2 (unassigned + open)
    t1_id = client.post(
        "/api/v1/tickets",
        headers=c1_headers,
        json={"subject": "Ticket 1", "description": "Desc 1"},
    ).json()["data"]["id"]

    t2_id = client.post(
        "/api/v1/tickets",
        headers=c1_headers,
        json={"subject": "Ticket 2", "description": "Desc 2"},
    ).json()["data"]["id"]

    # t1-কে Agent A-তে অ্যাসাইন ও Pending করা
    client.patch(
        f"/api/v1/tickets/{t1_id}/assign",
        headers=owner_headers,
        json={"assignee_id": agent_id},
    )
    client.patch(
        f"/api/v1/tickets/{t1_id}/status",
        headers=agent_headers,
        json={"status": "pending"},
    )

    # DESK-06: Agent A এর My tickets -> শুধু t1
    mine = client.get("/api/v1/tickets?view=mine", headers=agent_headers).json()["data"]
    assert [t["id"] for t in mine] == [t1_id]

    # DESK-06: Unassigned -> শুধু t2
    unassigned = client.get(
        "/api/v1/tickets?view=unassigned", headers=agent_headers
    ).json()["data"]
    assert [t["id"] for t in unassigned] == [t2_id]

    # DESK-06: All + status=pending -> শুধু t1
    pending = client.get(
        "/api/v1/tickets?view=all&status=pending", headers=agent_headers
    ).json()["data"]
    assert [t["id"] for t in pending] == [t1_id]

    # BASE-05: C2 যদি C1-এর টিকেট দেখতে চায় -> 404
    other_cust = client.get(f"/api/v1/tickets/{t1_id}", headers=c2_headers)
    assert other_cust.status_code == 404