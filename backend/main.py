from typing import Optional
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import Workspace, User, Ticket
from state_machine import validate_transition, InvalidStatusTransitionError
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    require_roles,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Team Delta Helpdesk API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SignupRequest(BaseModel):
    company_name: str
    slug: str
    name: str
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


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


@app.get("/api/v1/health")
def health_check():
    return {"data": {"status": "ok", "service": "helpdesk-api"}, "error": None}


@app.post("/api/v1/auth/signup", status_code=201)
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    if db.query(Workspace).filter(Workspace.slug == req.slug).first():
        raise HTTPException(status_code=400, detail="Workspace slug already taken")

    workspace = Workspace(name=req.company_name, slug=req.slug.lower().strip())
    db.add(workspace)
    db.flush()

    owner = User(
        workspace_id=workspace.id,
        name=req.name,
        email=req.email.lower().strip(),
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
            },
            "workspace": {
                "id": workspace.id,
                "name": workspace.name,
                "slug": workspace.slug,
            },
        },
        "error": None,
    }


@app.post("/api/v1/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.lower().strip()).first()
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
        },
        "error": None,
    }


@app.post("/api/v1/auth/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"data": {"message": "Logged out"}, "error": None}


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
    existing = db.query(User).filter(
        User.email == req.email.lower().strip(),
        User.workspace_id == current_user.workspace_id,
    ).first()
    if existing:
        raise HTTPException(
            status_code=400, detail="Email already exists in this workspace"
        )

    agent = User(
        workspace_id=current_user.workspace_id,
        name=req.name,
        email=req.email.lower().strip(),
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
    ).all()
    return {
        "data": [
            {"id": a.id, "name": a.name, "email": a.email, "role": a.role}
            for a in agents
        ],
        "error": None,
    }


@app.post("/api/v1/portal/{slug}/signup", status_code=201)
def customer_portal_signup(
    slug: str,
    req: CustomerSignupRequest,
    db: Session = Depends(get_db),
):
    workspace = (
        db.query(Workspace).filter(Workspace.slug == slug.lower().strip()).first()
    )
    if not workspace:
        raise HTTPException(status_code=404, detail="Company portal not found")

    existing = db.query(User).filter(
        User.email == req.email.lower().strip(),
        User.workspace_id == workspace.id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    customer = User(
        workspace_id=workspace.id,
        name=req.name,
        email=req.email.lower().strip(),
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
            },
            "workspace": {
                "id": workspace.id,
                "name": workspace.name,
                "slug": workspace.slug,
            },
        },
        "error": None,
    }


@app.post("/api/v1/tickets", status_code=201)
def create_ticket(
    req: CreateTicketRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    priority = req.priority.lower().strip()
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
        subject=req.subject.strip(),
        description=req.description.strip(),
        category=req.category.strip(),
        priority=priority,
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {
        "data": {
            "id": ticket.id,
            "number": ticket.number,
            "subject": ticket.subject,
            "description": ticket.description,
            "category": ticket.category,
            "status": ticket.status,
            "priority": ticket.priority,
            "customer_id": ticket.customer_id,
            "assignee_id": ticket.assignee_id,
        },
        "error": None,
    }


@app.get("/api/v1/tickets")
def list_tickets(
    view: Optional[str] = None,
    status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Ticket).filter(Ticket.workspace_id == current_user.workspace_id)

    if current_user.role == "customer":
        query = query.filter(Ticket.customer_id == current_user.id)
    else:
        # DESK-06: Agent lists -> mine, unassigned, all
        if view == "mine":
            query = query.filter(Ticket.assignee_id == current_user.id)
        elif view == "unassigned":
            query = query.filter(Ticket.assignee_id.is_(None))
        elif view not in (None, "", "all"):
            raise HTTPException(
                status_code=400, detail="view must be mine, unassigned, or all"
            )

    if status:
        status_val = status.lower().strip()
        if status_val not in {"open", "pending", "resolved", "closed"}:
            raise HTTPException(status_code=400, detail="Invalid status filter")
        query = query.filter(Ticket.status == status_val)

    tickets = query.order_by(Ticket.number.desc()).all()
    return {
        "data": [
            {
                "id": t.id,
                "number": t.number,
                "subject": t.subject,
                "category": t.category,
                "status": t.status,
                "priority": t.priority,
                "customer_id": t.customer_id,
                "assignee_id": t.assignee_id,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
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
    query = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    )
    if current_user.role == "customer":
        query = query.filter(Ticket.customer_id == current_user.id)

    ticket = query.first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return {
        "data": {
            "id": ticket.id,
            "number": ticket.number,
            "subject": ticket.subject,
            "description": ticket.description,
            "category": ticket.category,
            "status": ticket.status,
            "priority": ticket.priority,
            "customer_id": ticket.customer_id,
            "assignee_id": ticket.assignee_id,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        },
        "error": None,
    }


@app.patch("/api/v1/tickets/{ticket_id}/status")
def update_ticket_status(
    ticket_id: str,
    req: UpdateTicketStatusRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    try:
        new_status = validate_transition(ticket.status, req.status)
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ticket.status = new_status.value
    db.commit()
    db.refresh(ticket)
    return {
        "data": {"id": ticket.id, "number": ticket.number, "status": ticket.status},
        "error": None,
    }


@app.patch("/api/v1/tickets/{ticket_id}/assign")
def assign_ticket(
    ticket_id: str,
    req: AssignTicketRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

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
        },
        "error": None,
    }