from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_ticket_flow():
    # ১. Customer হিসেবে লগইন করে টোকেন নেওয়া
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "cust2@gmail.com", "password": "password123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # ২. নতুন টিকেট তৈরি করা
    create_res = client.post(
        "/api/v1/tickets",
        headers=headers,
        json={
            "subject": "Internet connection down",
            "description": "Router red light blinking since morning.",
            "priority": "high",
        },
    )
    assert create_res.status_code == 201
    ticket_id = create_res.json()["data"]["id"]

    # ৩. টিকেটের তালিকা দেখা
    list_res = client.get("/api/v1/tickets", headers=headers)
    assert list_res.status_code == 200
    assert any(t["id"] == ticket_id for t in list_res.json()["data"])

    # ৪. Customer স্ট্যাটাস বদলানোর চেষ্টা করলে 403 Forbidden আসবে
    patch_res = client.patch(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=headers,
        json={"status": "in_progress"},
    )
    assert patch_res.status_code == 403