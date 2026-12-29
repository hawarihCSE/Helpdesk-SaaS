import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from database import Base, engine, get_db
from models import Workspace, User, Ticket, Message, SavedReply, TicketRating
from state_machine import validate_transition, InvalidStatusTransitionError
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    require_roles,
)

Base.metadata.create_all(bind=engine)


def ensure_resolved_at_column():
    """Safely add nullable tickets.resolved_at to existing SQLite databases."""
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        cols = [row[1] for row in conn.execute(text("PRAGMA table_info(tickets)")).fetchall()]
        if "resolved_at" not in cols:
            conn.execute(text("ALTER TABLE tickets ADD COLUMN resolved_at DATETIME"))


ensure_resolved_at_column()

app = FastAPI(title="Team Delta Helpdesk API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"data": None, "error": str(exc.detail)},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(part) for part in first.get("loc", []) if part != "body")
    msg = first.get("msg", "Invalid request")
    detail = f"{field}: {msg}" if field else msg
    return JSONResponse(
        status_code=422,
        content={"data": None, "error": detail},
    )


# ---------------------------------------------------------------------------
# Helpers (UTC timestamps & DESK-05 Overdue calculation on read)
# ---------------------------------------------------------------------------

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")
OVERDUE_AFTER = timedelta(hours=24)
AUTO_CLOSE_AFTER = timedelta(days=3)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc_iso(dt: Optional[datetime]) -> Optional[str]:
    utc_dt = ensure_utc(dt)
    return utc_dt.isoformat() if utc_dt else None


def normalize_slug(raw_slug: str) -> str:
    return raw_slug.lower().strip()


def compute_ticket_metadata(db: Session, workspace_id: str, tickets: list[Ticket]):
    """Batch-load users, message aggregates, and ratings strictly inside workspace_id."""
    if not tickets:
        return {}, {}, {}, set(), {}, {}, {}

    ticket_ids = [t.id for t in tickets]

    users = db.query(User).filter(User.workspace_id == workspace_id).all()
    users_by_id = {u.id: u for u in users}

    messages = (
        db.query(Message)
        .filter(
            Message.workspace_id == workspace_id,
            Message.ticket_id.in_(ticket_ids),
        )
        .order_by(Message.created_at.asc())
        .all()
    )

    public_reply_counts: dict[str, int] = {}
    note_counts: dict[str, int] = {}
    agent_replied_ids: set[str] = set()
    last_public_at: dict[str, datetime] = {}
    last_any_at: dict[str, datetime] = {}

    for m in messages:
        msg_dt = ensure_utc(m.created_at)
        if msg_dt and (m.ticket_id not in last_any_at or msg_dt > last_any_at[m.ticket_id]):
            last_any_at[m.ticket_id] = msg_dt

        if m.is_internal:
            note_counts[m.ticket_id] = note_counts.get(m.ticket_id, 0) + 1
        else:
            public_reply_counts[m.ticket_id] = public_reply_counts.get(m.ticket_id, 0) + 1
            if msg_dt and (
                m.ticket_id not in last_public_at or msg_dt > last_public_at[m.ticket_id]
            ):
                last_public_at[m.ticket_id] = msg_dt

            author = users_by_id.get(m.author_id)
            if author and author.role in {"owner", "agent"}:
                agent_replied_ids.add(m.ticket_id)

    ratings = (
        db.query(TicketRating)
        .filter(
            TicketRating.workspace_id == workspace_id,
            TicketRating.ticket_id.in_(ticket_ids),
        )
        .all()
    )
    ratings_by_ticket = {r.ticket_id: r for r in ratings}

    return (
        users_by_id,
        public_reply_counts,
        note_counts,
        agent_replied_ids,
        last_public_at,
        last_any_at,
        ratings_by_ticket,
    )


def is_ticket_overdue(ticket: Ticket, agent_replied_ids: set[str], now_utc: datetime) -> bool:
    """DESK-05: True if no public agent reply >24h after creation (never stored)."""
    if ticket.status == "closed":
        return False
    if ticket.id in agent_replied_ids:
        return False
    created = ensure_utc(ticket.created_at)
    if not created:
        return False
    return (now_utc - created) > OVERDUE_AFTER


def auto_close_stale_resolved(db: Session, workspace_id: str) -> int:
    """DESK-08: Auto-close Resolved tickets >=3 days old with no customer reply after resolved_at."""
    now_utc = datetime.now(timezone.utc)
    resolved_tickets = (
        db.query(Ticket)
        .filter(
            Ticket.workspace_id == workspace_id,
            Ticket.status == "resolved",
            Ticket.resolved_at.isnot(None),
        )
        .all()
    )
    candidates = [
        t
        for t in resolved_tickets
        if (now_utc - ensure_utc(t.resolved_at)) >= AUTO_CLOSE_AFTER
    ]
    if not candidates:
        return 0

    cand_ids = [t.id for t in candidates]
    customers = (
        db.query(User.id)
        .filter(User.workspace_id == workspace_id, User.role == "customer")
        .all()
    )
    customer_ids = {row[0] for row in customers}

    customer_msgs = (
        db.query(Message)
        .filter(
            Message.workspace_id == workspace_id,
            Message.ticket_id.in_(cand_ids),
            Message.is_internal.is_(False),
            Message.author_id.in_(customer_ids),
        )
        .all()
        if customer_ids
        else []
    )

    latest_customer_reply: dict[str, datetime] = {}
    for m in customer_msgs:
        msg_dt = ensure_utc(m.created_at)
        if msg_dt and (
            m.ticket_id not in latest_customer_reply
            or msg_dt > latest_customer_reply[m.ticket_id]
        ):
            latest_customer_reply[m.ticket_id] = msg_dt

    closed_count = 0
    for ticket in candidates:
        resolved_dt = ensure_utc(ticket.resolved_at)
        last_reply_dt = latest_customer_reply.get(ticket.id)
        if last_reply_dt and resolved_dt and last_reply_dt >= resolved_dt:
            continue
        new_status = validate_transition(ticket.status, "closed")
        ticket.status = new_status.value
        ticket.resolved_at = None
        closed_count += 1

    if closed_count:
        db.commit()
    return closed_count


def serialize_rating(rating: Optional[TicketRating]) -> Optional[dict]:
    if not rating:
        return None
    return {
        "stars": rating.stars,
        "comment": rating.comment or "",
        "created_at": to_utc_iso(rating.created_at),
    }


def serialize_ticket(
    ticket: Ticket,
    users_by_id: dict[str, User],
    public_reply_counts: dict[str, int],
    note_counts: dict[str, int],
    agent_replied_ids: set[str],
    last_public_at: dict[str, datetime],
    last_any_at: dict[str, datetime],
    include_agent_fields: bool,
    now_utc: datetime,
    ratings_by_ticket: Optional[dict[str, TicketRating]] = None,
) -> dict:
    customer = users_by_id.get(ticket.customer_id)
    assignee = users_by_id.get(ticket.assignee_id) if ticket.assignee_id else None
    updated_source = (
        last_any_at.get(ticket.id) if include_agent_fields else last_public_at.get(ticket.id)
    ) or ticket.created_at

    payload = {
        "id": ticket.id,
        "number": ticket.number,
        "subject": ticket.subject,
        "description": ticket.description,
        "category": ticket.category,
        "status": ticket.status,
        "priority": ticket.priority,
        "customer_id": ticket.customer_id,
        "customer_name": customer.name if customer else "Unknown",
        "customer_email": customer.email if customer else "",
        "assignee_id": ticket.assignee_id,
        "assignee_name": assignee.name if assignee else None,
        "reply_count": public_reply_counts.get(ticket.id, 0),
        "created_at": to_utc_iso(ticket.created_at),
        "resolved_at": to_utc_iso(ticket.resolved_at),
        "updated_at": to_utc_iso(updated_source),
        "rating": serialize_rating(
            ratings_by_ticket.get(ticket.id) if ratings_by_ticket else None
        ),
    }
    if include_agent_fields:
        payload["note_count"] = note_counts.get(ticket.id, 0)
        payload["is_overdue"] = is_ticket_overdue(ticket, agent_replied_ids, now_utc)
    return payload


def serialize_message(message: Message, users_by_id: dict[str, User]) -> dict:
    author = users_by_id.get(message.author_id)
    return {
        "id": message.id,
        "ticket_id": message.ticket_id,
        "author_id": message.author_id,
        "author_name": author.name if author else "Unknown",
        "author_role": author.role if author else "unknown",
        "body": message.body,
        "is_internal": bool(message.is_internal),
        "created_at": to_utc_iso(message.created_at),
    }


def serialize_workspace(workspace: Workspace) -> dict:
    return {
        "id": workspace.id,
        "name": workspace.name,
        "slug": workspace.slug,
    }


def get_accessible_ticket(
    db: Session,
    ticket_id: str,
    current_user: User,
    customer_only_own: bool = True,
) -> Ticket:
    query = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    )
    if customer_only_own and current_user.role == "customer":
        query = query.filter(Ticket.customer_id == current_user.id)

    ticket = query.first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class SignupRequest(BaseModel):
    company_name: str
    slug: str
    name: str
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    workspace_slug: Optional[str] = None


class CreateAgentRequest(BaseModel):
    name: str
    email: EmailStr
    password: str


class CustomerSignupRequest(BaseModel):
    name: str
    email: EmailStr
    password: str


class CreateTicketRequest(BaseModel):
    subject: str
    description: str
    category: str = "General"
    priority: str = "normal"


class UpdateTicketStatusRequest(BaseModel):
    status: str


class AssignTicketRequest(BaseModel):
    assignee_id: str


class CreateMessageRequest(BaseModel):
    body: str
    is_internal: bool = False


class CreateSavedReplyRequest(BaseModel):
    title: str
    body: str


class CreateRatingRequest(BaseModel):
    stars: int
    comment: str = ""


# ---------------------------------------------------------------------------
# Health & Auth (BASE-01, BASE-02)
# ---------------------------------------------------------------------------

@app.get("/api/v1/health")
def health_check():
    return {"data": {"status": "ok", "service": "helpdesk-api"}, "error": None}


@app.post("/api/v1/auth/signup", status_code=201)
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    slug = normalize_slug(req.slug)
    company_name = req.company_name.strip()
    name = req.name.strip()
    email = req.email.lower().strip()

    if not company_name or not name:
        raise HTTPException(status_code=400, detail="Company name and your name are required")
    if not SLUG_PATTERN.match(slug):
        raise HTTPException(
            status_code=400,
            detail="Slug must be 3-50 characters using lowercase letters, numbers, and hyphens",
        )
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    if db.query(Workspace).filter(Workspace.slug == slug).first():
        raise HTTPException(status_code=400, detail="Workspace slug already taken")

    workspace = Workspace(name=company_name, slug=slug)
    db.add(workspace)
    db.flush()

    owner = User(
        workspace_id=workspace.id,
        name=name,
        email=email,
        password_hash=hash_password(req.password),
        role="owner",
    )
    db.add(owner)
    db.commit()
    db.refresh(owner)

    token = create_access_token(owner)
    return {
        "data": {
            "token": token,
            "user": {
                "id": owner.id,
                "name": owner.name,
                "email": owner.email,
                "role": owner.role,
                "workspace_id": owner.workspace_id,
            },
            "workspace": serialize_workspace(workspace),
        },
        "error": None,
    }


@app.post("/api/v1/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    email = req.email.lower().strip()

    if req.workspace_slug:
        slug = normalize_slug(req.workspace_slug)
        workspace = db.query(Workspace).filter(Workspace.slug == slug).first()
        if not workspace:
            raise HTTPException(status_code=404, detail="Company portal not found")
        user = (
            db.query(User)
            .filter(User.email == email, User.workspace_id == workspace.id)
            .first()
        )
    else:
        matches = db.query(User).filter(User.email == email).all()
        if len(matches) > 1:
            raise HTTPException(
                status_code=400,
                detail="This email belongs to multiple workspaces. Please sign in from your company portal URL.",
            )
        user = matches[0] if matches else None
        workspace = (
            db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
            if user
            else None
        )

    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user)
    return {
        "data": {
            "token": token,
            "user": {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "role": user.role,
                "workspace_id": user.workspace_id,
            },
            "workspace": serialize_workspace(workspace) if workspace else None,
        },
        "error": None,
    }


@app.post("/api/v1/auth/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"data": {"message": "Logged out"}, "error": None}


@app.get("/api/v1/auth/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    workspace = db.query(Workspace).filter(Workspace.id == current_user.workspace_id).first()
    return {
        "data": {
            "user": {
                "id": current_user.id,
                "name": current_user.name,
                "email": current_user.email,
                "role": current_user.role,
                "workspace_id": current_user.workspace_id,
            },
            "workspace": serialize_workspace(workspace) if workspace else None,
        },
        "error": None,
    }


# ---------------------------------------------------------------------------
# Users & Agents (BASE-04, BASE-05)
# ---------------------------------------------------------------------------

@app.get("/api/v1/users/{user_id}")
def get_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(
        User.id == user_id,
        User.workspace_id == current_user.workspace_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "data": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        },
        "error": None,
    }


@app.post("/api/v1/agents", status_code=201)
def create_agent(
    req: CreateAgentRequest,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    email = req.email.lower().strip()
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Agent name is required")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    existing = db.query(User).filter(
        User.email == email,
        User.workspace_id == current_user.workspace_id,
    ).first()
    if existing:
        raise HTTPException(
            status_code=400, detail="Email already exists in this workspace"
        )

    agent = User(
        workspace_id=current_user.workspace_id,
        name=name,
        email=email,
        password_hash=hash_password(req.password),
        role="agent",
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)

    return {
        "data": {
            "id": agent.id,
            "name": agent.name,
            "email": agent.email,
            "role": agent.role,
        },
        "error": None,
    }


@app.get("/api/v1/agents")
def list_agents(
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    agents = db.query(User).filter(
        User.workspace_id == current_user.workspace_id,
        User.role.in_(["owner", "agent"]),
    ).order_by(User.created_at.asc()).all()
    return {
        "data": [
            {"id": a.id, "name": a.name, "email": a.email, "role": a.role}
            for a in agents
        ],
        "error": None,
    }


# ---------------------------------------------------------------------------
# Customer Portal (BASE-05, DESK-04)
# ---------------------------------------------------------------------------

@app.get("/api/v1/portal/{slug}")
def get_portal(slug: str, db: Session = Depends(get_db)):
    normalized = normalize_slug(slug)
    workspace = db.query(Workspace).filter(Workspace.slug == normalized).first()
    if not workspace:
        raise HTTPException(status_code=404, detail="Company portal not found")
    return {"data": serialize_workspace(workspace), "error": None}


@app.post("/api/v1/portal/{slug}/signup", status_code=201)
def customer_portal_signup(
    slug: str,
    req: CustomerSignupRequest,
    db: Session = Depends(get_db),
):
    normalized = normalize_slug(slug)
    workspace = db.query(Workspace).filter(Workspace.slug == normalized).first()
    if not workspace:
        raise HTTPException(status_code=404, detail="Company portal not found")

    email = req.email.lower().strip()
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    existing = db.query(User).filter(
        User.email == email,
        User.workspace_id == workspace.id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    customer = User(
        workspace_id=workspace.id,
        name=name,
        email=email,
        password_hash=hash_password(req.password),
        role="customer",
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)

    token = create_access_token(customer)
    return {
        "data": {
            "token": token,
            "user": {
                "id": customer.id,
                "name": customer.name,
                "email": customer.email,
                "role": customer.role,
                "workspace_id": customer.workspace_id,
            },
            "workspace": serialize_workspace(workspace),
        },
        "error": None,
    }


@app.get("/api/v1/portal/tickets/{ticket_id}/messages")
def list_portal_ticket_messages(
    ticket_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """DESK-04: Customer API strictly filters out internal notes on the server."""
    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=True)

    messages = (
        db.query(Message)
        .filter(
            Message.workspace_id == current_user.workspace_id,
            Message.ticket_id == ticket.id,
            Message.is_internal.is_(False),
        )
        .order_by(Message.created_at.asc())
        .all()
    )
    author_ids = {m.author_id for m in messages}
    users = (
        db.query(User)
        .filter(User.workspace_id == current_user.workspace_id, User.id.in_(author_ids))
        .all()
        if author_ids
        else []
    )
    users_by_id = {u.id: u for u in users}
    return {
        "data": [serialize_message(m, users_by_id) for m in messages],
        "error": None,
    }


@app.post("/api/v1/portal/tickets/{ticket_id}/messages", status_code=201)
def create_portal_ticket_message(
    ticket_id: str,
    req: CreateMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.is_internal:
        raise HTTPException(status_code=403, detail="Customers cannot create internal notes")
    return _create_message(db, ticket_id, current_user, req.body, is_internal=False)


# ---------------------------------------------------------------------------
# Tickets (DESK-01, DESK-02, DESK-03, DESK-05, DESK-06)
# ---------------------------------------------------------------------------

@app.post("/api/v1/tickets", status_code=201)
def create_ticket(
    req: CreateTicketRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subject = req.subject.strip()
    description = req.description.strip()
    category = req.category.strip() or "General"
    priority = req.priority.lower().strip()

    if not subject or not description:
        raise HTTPException(status_code=400, detail="Subject and description are required")
    if priority not in {"low", "normal", "high"}:
        raise HTTPException(
            status_code=400, detail="Priority must be low, normal, or high"
        )

    max_num = (
        db.query(func.max(Ticket.number))
        .filter(Ticket.workspace_id == current_user.workspace_id)
        .scalar()
    )
    next_number = (max_num or 0) + 1

    ticket = Ticket(
        workspace_id=current_user.workspace_id,
        number=next_number,
        customer_id=current_user.id,
        subject=subject,
        description=description,
        category=category,
        priority=priority,
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    now_utc = datetime.now(timezone.utc)
    include_agent_fields = current_user.role in {"owner", "agent"}
    users_by_id = {current_user.id: current_user}
    return {
        "data": serialize_ticket(
            ticket,
            users_by_id,
            {},
            {},
            set(),
            {},
            {},
            include_agent_fields,
            now_utc,
        ),
        "error": None,
    }


@app.get("/api/v1/tickets/summary")
def tickets_summary(
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    """Real queue counts strictly scoped to current_user.workspace_id."""
    auto_close_stale_resolved(db, current_user.workspace_id)
    tickets = (
        db.query(Ticket)
        .filter(Ticket.workspace_id == current_user.workspace_id)
        .all()
    )
    _, _, _, agent_replied_ids, _, _, _ = compute_ticket_metadata(
        db, current_user.workspace_id, tickets
    )
    now_utc = datetime.now(timezone.utc)

    return {
        "data": {
            "all": len(tickets),
            "open": sum(1 for t in tickets if t.status == "open"),
            "pending": sum(1 for t in tickets if t.status == "pending"),
            "resolved": sum(1 for t in tickets if t.status == "resolved"),
            "closed": sum(1 for t in tickets if t.status == "closed"),
            "unassigned": sum(1 for t in tickets if t.assignee_id is None),
            "mine": sum(1 for t in tickets if t.assignee_id == current_user.id),
            "overdue": sum(
                1 for t in tickets if is_ticket_overdue(t, agent_replied_ids, now_utc)
            ),
        },
        "error": None,
    }


@app.get("/api/v1/tickets")
def list_tickets(
    view: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto_close_stale_resolved(db, current_user.workspace_id)
    query = db.query(Ticket).filter(Ticket.workspace_id == current_user.workspace_id)
    include_agent_fields = current_user.role in {"owner", "agent"}

    overdue_only = False
    if current_user.role == "customer":
        query = query.filter(Ticket.customer_id == current_user.id)
    else:
        # DESK-06: Agent lists -> mine, unassigned, all (+ overdue)
        if view == "mine":
            query = query.filter(Ticket.assignee_id == current_user.id)
        elif view == "unassigned":
            query = query.filter(Ticket.assignee_id.is_(None))
        elif view == "overdue":
            overdue_only = True
        elif view not in (None, "", "all"):
            raise HTTPException(
                status_code=400,
                detail="view must be mine, unassigned, overdue, or all",
            )

    if status:
        status_val = status.lower().strip()
        if status_val not in {"open", "pending", "resolved", "closed"}:
            raise HTTPException(status_code=400, detail="Invalid status filter")
        query = query.filter(Ticket.status == status_val)

    if priority:
        priority_val = priority.lower().strip()
        if priority_val not in {"low", "normal", "high"}:
            raise HTTPException(status_code=400, detail="Invalid priority filter")
        query = query.filter(Ticket.priority == priority_val)

    tickets = query.order_by(Ticket.number.desc()).all()
    (
        users_by_id,
        public_reply_counts,
        note_counts,
        agent_replied_ids,
        last_public_at,
        last_any_at,
        ratings_by_ticket,
    ) = compute_ticket_metadata(db, current_user.workspace_id, tickets)
    now_utc = datetime.now(timezone.utc)

    if overdue_only:
        tickets = [
            t for t in tickets if is_ticket_overdue(t, agent_replied_ids, now_utc)
        ]

    return {
        "data": [
            serialize_ticket(
                t,
                users_by_id,
                public_reply_counts,
                note_counts,
                agent_replied_ids,
                last_public_at,
                last_any_at,
                include_agent_fields,
                now_utc,
                ratings_by_ticket,
            )
            for t in tickets
        ],
        "error": None,
    }


@app.get("/api/v1/tickets/{ticket_id}")
def get_ticket(
    ticket_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto_close_stale_resolved(db, current_user.workspace_id)
    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=True)
    (
        users_by_id,
        public_reply_counts,
        note_counts,
        agent_replied_ids,
        last_public_at,
        last_any_at,
        ratings_by_ticket,
    ) = compute_ticket_metadata(db, current_user.workspace_id, [ticket])
    now_utc = datetime.now(timezone.utc)

    return {
        "data": serialize_ticket(
            ticket,
            users_by_id,
            public_reply_counts,
            note_counts,
            agent_replied_ids,
            last_public_at,
            last_any_at,
            current_user.role in {"owner", "agent"},
            now_utc,
            ratings_by_ticket,
        ),
        "error": None,
    }


@app.patch("/api/v1/tickets/{ticket_id}/status")
def update_ticket_status(
    ticket_id: str,
    req: UpdateTicketStatusRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=False)

    try:
        new_status = validate_transition(ticket.status, req.status)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if new_status.value == "resolved" and ticket.status != "resolved":
        ticket.resolved_at = datetime.now(timezone.utc)
    elif new_status.value != "resolved":
        ticket.resolved_at = None

    ticket.status = new_status.value
    db.commit()
    db.refresh(ticket)
    return {
        "data": {
            "id": ticket.id,
            "number": ticket.number,
            "status": ticket.status,
            "resolved_at": to_utc_iso(ticket.resolved_at),
        },
        "error": None,
    }


@app.patch("/api/v1/tickets/{ticket_id}/assign")
def assign_ticket(
    ticket_id: str,
    req: AssignTicketRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=False)

    assignee = db.query(User).filter(
        User.id == req.assignee_id,
        User.workspace_id == current_user.workspace_id,
        User.role.in_(["owner", "agent"]),
    ).first()
    if not assignee:
        raise HTTPException(
            status_code=404, detail="Agent not found in this workspace"
        )

    ticket.assignee_id = assignee.id
    db.commit()
    db.refresh(ticket)
    return {
        "data": {
            "id": ticket.id,
            "number": ticket.number,
            "assignee_id": ticket.assignee_id,
            "assignee_name": assignee.name,
        },
        "error": None,
    }


# ---------------------------------------------------------------------------
# Messages & Internal Notes (DESK-04)
# ---------------------------------------------------------------------------

def _create_message(
    db: Session,
    ticket_id: str,
    current_user: User,
    raw_body: str,
    is_internal: bool,
):
    body = raw_body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=True)

    if current_user.role == "customer" and is_internal:
        raise HTTPException(status_code=403, detail="Customers cannot create internal notes")

    if ticket.status == "closed" and not is_internal:
        raise HTTPException(
            status_code=400, detail="Closed tickets are final and cannot receive new replies"
        )

    msg = Message(
        workspace_id=current_user.workspace_id,
        ticket_id=ticket.id,
        author_id=current_user.id,
        body=body,
        is_internal=bool(is_internal) if current_user.role in {"owner", "agent"} else False,
    )
    db.add(msg)

    # PDF p. 4: When a customer replies to Pending or Resolved, it goes back to Open.
    if current_user.role == "customer" and ticket.status in {"pending", "resolved"}:
        ticket.status = validate_transition(ticket.status, "open").value
        ticket.resolved_at = None

    db.commit()
    db.refresh(msg)
    db.refresh(ticket)

    data = serialize_message(msg, {current_user.id: current_user})
    data["ticket_status"] = ticket.status
    return {"data": data, "error": None}


@app.get("/api/v1/tickets/{ticket_id}/messages")
def list_ticket_messages(
    ticket_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=True)

    query = db.query(Message).filter(
        Message.workspace_id == current_user.workspace_id,
        Message.ticket_id == ticket.id,
    )
    # DESK-04: Never return internal notes to customers!
    if current_user.role == "customer":
        query = query.filter(Message.is_internal.is_(False))

    messages = query.order_by(Message.created_at.asc()).all()
    author_ids = {m.author_id for m in messages}
    users = (
        db.query(User)
        .filter(User.workspace_id == current_user.workspace_id, User.id.in_(author_ids))
        .all()
        if author_ids
        else []
    )
    users_by_id = {u.id: u for u in users}
    return {
        "data": [serialize_message(m, users_by_id) for m in messages],
        "error": None,
    }


@app.post("/api/v1/tickets/{ticket_id}/messages", status_code=201)
def create_ticket_message(
    ticket_id: str,
    req: CreateMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _create_message(db, ticket_id, current_user, req.body, req.is_internal)


# ---------------------------------------------------------------------------
# Saved Replies (DESK-09)
# ---------------------------------------------------------------------------

@app.get("/api/v1/saved-replies")
def list_saved_replies(
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    replies = (
        db.query(SavedReply)
        .filter(SavedReply.workspace_id == current_user.workspace_id)
        .order_by(SavedReply.created_at.desc())
        .all()
    )
    return {
        "data": [
            {
                "id": r.id,
                "title": r.title,
                "body": r.body,
                "created_at": to_utc_iso(r.created_at),
            }
            for r in replies
        ],
        "error": None,
    }


@app.post("/api/v1/saved-replies", status_code=201)
def create_saved_reply(
    req: CreateSavedReplyRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    title = req.title.strip()
    body = req.body.strip()
    if not title or not body:
        raise HTTPException(status_code=400, detail="Title and body are required")

    reply = SavedReply(
        workspace_id=current_user.workspace_id,
        title=title,
        body=body,
        created_by=current_user.id,
    )
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return {
        "data": {
            "id": reply.id,
            "title": reply.title,
            "body": reply.body,
            "created_at": to_utc_iso(reply.created_at),
        },
        "error": None,
    }


@app.delete("/api/v1/saved-replies/{reply_id}")
def delete_saved_reply(
    reply_id: str,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    reply = (
        db.query(SavedReply)
        .filter(
            SavedReply.id == reply_id,
            SavedReply.workspace_id == current_user.workspace_id,
        )
        .first()
    )
    if not reply:
        raise HTTPException(status_code=404, detail="Saved reply not found")

    db.delete(reply)
    db.commit()
    return {"data": {"deleted": True, "id": reply_id}, "error": None}


# ---------------------------------------------------------------------------
# Ticket Ratings (DESK-10)
# ---------------------------------------------------------------------------

@app.post("/api/v1/portal/tickets/{ticket_id}/rating", status_code=201)
def create_ticket_rating(
    ticket_id: str,
    req: CreateRatingRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    if req.stars < 1 or req.stars > 5:
        raise HTTPException(status_code=400, detail="Stars must be between 1 and 5")

    ticket = get_accessible_ticket(db, ticket_id, current_user, customer_only_own=True)
    if ticket.status not in {"resolved", "closed"}:
        raise HTTPException(
            status_code=400,
            detail="You can rate a ticket only after it is Resolved",
        )

    existing = (
        db.query(TicketRating)
        .filter(
            TicketRating.workspace_id == current_user.workspace_id,
            TicketRating.ticket_id == ticket.id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="This ticket has already been rated")

    rating = TicketRating(
        workspace_id=current_user.workspace_id,
        ticket_id=ticket.id,
        customer_id=current_user.id,
        stars=req.stars,
        comment=req.comment.strip(),
    )
    db.add(rating)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="This ticket has already been rated")

    db.refresh(rating)
    return {"data": serialize_rating(rating), "error": None}
