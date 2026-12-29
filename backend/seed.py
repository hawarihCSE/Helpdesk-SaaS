"""BASE-11: Idempotent demo data seeder for Team Delta Helpdesk (DhakaNet Support).

Run from backend/:
    python seed.py
"""

from datetime import datetime, timedelta, timezone

from auth import hash_password
from database import Base, SessionLocal, engine
from models import Message, Ticket, User, Workspace


DEMO_SLUG = "dhakanet"
DEMO_PASSWORD = "demo-password-123"


def seed_demo_data():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(Workspace).filter(Workspace.slug == DEMO_SLUG).first()
        if existing:
            print(f"Workspace '{DEMO_SLUG}' already exists — skipping seed.")
            return

        now = datetime.now(timezone.utc)

        workspace = Workspace(
            name="DhakaNet Support",
            slug=DEMO_SLUG,
            created_at=now - timedelta(days=14),
        )
        db.add(workspace)
        db.flush()

        owner = User(
            workspace_id=workspace.id,
            name="Hawarih",
            email="owner@dhakanet.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="owner",
            created_at=now - timedelta(days=14),
        )
        agent_rafid = User(
            workspace_id=workspace.id,
            name="Rafid Samnan",
            email="rafid@dhakanet.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="agent",
            created_at=now - timedelta(days=12),
        )
        agent_ritu = User(
            workspace_id=workspace.id,
            name="Ritu Rahman",
            email="ritu@dhakanet.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="agent",
            created_at=now - timedelta(days=12),
        )
        cust_nusrat = User(
            workspace_id=workspace.id,
            name="Nusrat Jahan",
            email="nusrat@customer.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="customer",
            created_at=now - timedelta(days=10),
        )
        cust_imran = User(
            workspace_id=workspace.id,
            name="Imran Hossain",
            email="imran@customer.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="customer",
            created_at=now - timedelta(days=8),
        )
        cust_farhana = User(
            workspace_id=workspace.id,
            name="Farhana Karim",
            email="farhana@customer.demo",
            password_hash=hash_password(DEMO_PASSWORD),
            role="customer",
            created_at=now - timedelta(days=6),
        )
        db.add_all([owner, agent_rafid, agent_ritu, cust_nusrat, cust_imran, cust_farhana])
        db.flush()

        # 1. Overdue (>24h, internal note only — no public agent reply yet!)
        t1 = Ticket(
            workspace_id=workspace.id,
            number=1042,
            customer_id=cust_nusrat.id,
            assignee_id=agent_rafid.id,
            subject="Internet down since last night in Dhanmondi",
            description="The router LOS light is blinking red and no websites load since 9 PM.",
            category="Connection",
            priority="high",
            status="open",
            created_at=now - timedelta(hours=30),
        )
        # 2. Unassigned fresh ticket (Open, NOT overdue)
        t2 = Ticket(
            workspace_id=workspace.id,
            number=1043,
            customer_id=cust_imran.id,
            assignee_id=None,
            subject="Cannot open billing invoice PDF for December",
            description="Clicking download spins for a second and resets with no error message.",
            category="Billing",
            priority="high",
            status="open",
            created_at=now - timedelta(hours=4),
        )
        # 3. Pending ticket (waiting on customer, has public reply + internal note)
        t3 = Ticket(
            workspace_id=workspace.id,
            number=1041,
            customer_id=cust_imran.id,
            assignee_id=owner.id,
            subject="Router keeps restarting every 20 minutes",
            description="Since Tuesday the Wi-Fi drops and the router reboots automatically.",
            category="Hardware",
            priority="normal",
            status="pending",
            created_at=now - timedelta(hours=28),
        )
        # 4. Resolved ticket
        t4 = Ticket(
            workspace_id=workspace.id,
            number=1039,
            customer_id=cust_farhana.id,
            assignee_id=agent_ritu.id,
            subject="Wrong plan amount shown on monthly bill",
            description="I switched to the 20 Mbps plan last month but was billed for 40 Mbps.",
            category="Billing",
            priority="normal",
            status="resolved",
            created_at=now - timedelta(days=3),
        )
        # 5. Closed ticket (final)
        t5 = Ticket(
            workspace_id=workspace.id,
            number=1035,
            customer_id=cust_nusrat.id,
            assignee_id=owner.id,
            subject="Change Wi-Fi SSID and password",
            description="Please help update my home Wi-Fi name and password.",
            category="Account",
            priority="low",
            status="closed",
            created_at=now - timedelta(days=5),
        )
        # 6. Overdue unassigned ticket
        t6 = Ticket(
            workspace_id=workspace.id,
            number=1040,
            customer_id=cust_farhana.id,
            assignee_id=None,
            subject="Slow speeds during evening peak hours",
            description="Getting only 3 Mbps on a 30 Mbps package between 8 PM and 11 PM.",
            category="Connection",
            priority="normal",
            status="open",
            created_at=now - timedelta(hours=27),
        )
        db.add_all([t1, t2, t3, t4, t5, t6])
        db.flush()

        messages = [
            # Ticket 1042: Customer message + INTERNAL NOTE ONLY (stays Overdue!)
            Message(
                workspace_id=workspace.id,
                ticket_id=t1.id,
                author_id=cust_nusrat.id,
                body="My internet stopped working last night. The LOS light on the ONU is red.",
                is_internal=False,
                created_at=now - timedelta(hours=30),
            ),
            Message(
                workspace_id=workspace.id,
                ticket_id=t1.id,
                author_id=agent_rafid.id,
                body="Internal note: customer's router is 4 years old. Check line attenuation and offer upgrade plan.",
                is_internal=True,
                created_at=now - timedelta(hours=12),
            ),
            # Ticket 1041: Customer + internal note + agent reply + customer follow-up
            Message(
                workspace_id=workspace.id,
                ticket_id=t3.id,
                author_id=cust_imran.id,
                body="Router keeps rebooting while I am on Zoom calls. Happens 3-4 times an hour.",
                is_internal=False,
                created_at=now - timedelta(hours=28),
            ),
            Message(
                workspace_id=workspace.id,
                ticket_id=t3.id,
                author_id=owner.id,
                body="Internal note: could be a faulty power adapter in the Gulshan batch.",
                is_internal=True,
                created_at=now - timedelta(hours=25),
            ),
            Message(
                workspace_id=workspace.id,
                ticket_id=t3.id,
                author_id=owner.id,
                body="Hi Imran, could you share a photo of the router model label and tell us if the power LED flickers before rebooting?",
                is_internal=False,
                created_at=now - timedelta(hours=20),
            ),
            # Ticket 1039: Resolved conversation
            Message(
                workspace_id=workspace.id,
                ticket_id=t4.id,
                author_id=cust_farhana.id,
                body="I was charged for 40 Mbps instead of 20 Mbps on invoice #8812.",
                is_internal=False,
                created_at=now - timedelta(days=3),
            ),
            Message(
                workspace_id=workspace.id,
                ticket_id=t4.id,
                author_id=agent_ritu.id,
                body="Sorry for the confusion! We confirmed the plan change and adjusted your invoice. You should see the updated total now.",
                is_internal=False,
                created_at=now - timedelta(days=2, hours=18),
            ),
            # Ticket 1035: Closed conversation
            Message(
                workspace_id=workspace.id,
                ticket_id=t5.id,
                author_id=agent_ritu.id,
                body="We walked you through updating the Wi-Fi name and password. Let us know if you need anything else!",
                is_internal=False,
                created_at=now - timedelta(days=4, hours=20),
            ),
        ]
        db.add_all(messages)
        db.commit()

        print("Seeded DhakaNet Support demo workspace successfully.")
        print(f"Portal URL path: /support/{DEMO_SLUG}")
        print("Created demo accounts for roles: owner, agent, customer (see seed.py for demo credentials).")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()
