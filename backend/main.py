from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import Workspace, User, Ticket, Message
from auth import hash_password, verify_password, create_access_token, get_current_user, require_roles
from overdue import has_agent_public_reply, is_ticket_overdue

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

class AgentMessageRequest(BaseModel):
    body: str = Field(..., min_length=1)
    is_internal: bool = False

class CustomerMessageRequest(BaseModel):
    body: str = Field(..., min_length=1)

def serialize_message(message: Message) -> dict:
    return {
        "id": message.id,
        "workspace_id": message.workspace_id,
        "ticket_id": message.ticket_id,
        "author_id": message.author_id,
        "body": message.body,
        "is_internal": message.is_internal,
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }

def serialize_ticket_for_agent(db: Session, ticket: Ticket) -> dict:
    replied = has_agent_public_reply(db, ticket.workspace_id, ticket.id)
    return {
        "id": ticket.id,
        "workspace_id": ticket.workspace_id,
        "number": ticket.number,
        "customer_id": ticket.customer_id,
        "assignee_id": ticket.assignee_id,
        "subject": ticket.subject,
        "category": ticket.category,
        "priority": ticket.priority,
        "status": ticket.status,
        "is_overdue": is_ticket_overdue(ticket, replied),
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }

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
            "user": {"id": owner.id, "name": owner.name, "email": owner.email, "role": owner.role},
            "workspace": {"id": workspace.id, "name": workspace.name, "slug": workspace.slug},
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
            "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "workspace_id": user.workspace_id},
        },
        "error": None,
    }

@app.post("/api/v1/auth/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"data": {"message": "Logged out"}, "error": None}

@app.get("/api/v1/users/{user_id}")
def get_user(user_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(
        User.id == user_id,
        User.workspace_id == current_user.workspace_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"data": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}, "error": None}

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
        raise HTTPException(status_code=400, detail="Email already exists in this workspace")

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
        "data": {"id": agent.id, "name": agent.name, "email": agent.email, "role": agent.role},
        "error": None,
    }

@app.post("/api/v1/portal/{slug}/signup", status_code=201)
def customer_portal_signup(
    slug: str,
    req: CustomerSignupRequest,
    db: Session = Depends(get_db),
):
    workspace = db.query(Workspace).filter(Workspace.slug == slug.lower().strip()).first()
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
            "user": {"id": customer.id, "name": customer.name, "email": customer.email, "role": customer.role},
            "workspace": {"id": workspace.id, "name": workspace.name, "slug": workspace.slug},
        },
        "error": None,
    }

# --- DESK-05 (Rafid Samnan): Agent ticket endpoints with calculated Overdue flag ---

@app.get("/api/v1/tickets")
def list_tickets_for_agent(
    status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    query = db.query(Ticket).filter(Ticket.workspace_id == current_user.workspace_id)
    if status:
        query = query.filter(Ticket.status == status.lower().strip())
    tickets = query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).all()
    return {"data": [serialize_ticket_for_agent(db, t) for t in tickets], "error": None}

@app.get("/api/v1/tickets/{ticket_id}")
def get_ticket_for_agent(
    ticket_id: str,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return {"data": serialize_ticket_for_agent(db, ticket), "error": None}

# --- DESK-04 (Rafid Samnan): Agent/Owner replies & internal notes ---

@app.post("/api/v1/tickets/{ticket_id}/messages", status_code=201)
def create_agent_message(
    ticket_id: str,
    req: AgentMessageRequest,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    body = req.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="Message body cannot be empty")

    message = Message(
        workspace_id=current_user.workspace_id,
        ticket_id=ticket.id,
        author_id=current_user.id,
        body=body,
        is_internal=req.is_internal,
    )
    db.add(message)
    db.commit()
    db.refresh(message)

    return {"data": serialize_message(message), "error": None}

@app.get("/api/v1/tickets/{ticket_id}/messages")
def list_agent_messages(
    ticket_id: str,
    current_user: User = Depends(require_roles("owner", "agent")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    messages = (
        db.query(Message)
        .filter(
            Message.ticket_id == ticket.id,
            Message.workspace_id == current_user.workspace_id,
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    return {"data": [serialize_message(m) for m in messages], "error": None}

# --- DESK-04 (Rafid Samnan): Customer portal messages (NEVER returns internal notes) ---

@app.get("/api/v1/portal/tickets/{ticket_id}/messages")
def list_customer_messages(
    ticket_id: str,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
        Ticket.customer_id == current_user.id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    messages = (
        db.query(Message)
        .filter(
            Message.ticket_id == ticket.id,
            Message.workspace_id == current_user.workspace_id,
            Message.is_internal.is_(False),
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    return {"data": [serialize_message(m) for m in messages], "error": None}

@app.post("/api/v1/portal/tickets/{ticket_id}/messages", status_code=201)
def create_customer_message(
    ticket_id: str,
    req: CustomerMessageRequest,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id,
        Ticket.workspace_id == current_user.workspace_id,
        Ticket.customer_id == current_user.id,
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    body = req.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="Message body cannot be empty")

    # Force is_internal=False on the server so customers can never create internal notes
    message = Message(
        workspace_id=current_user.workspace_id,
        ticket_id=ticket.id,
        author_id=current_user.id,
        body=body,
        is_internal=False,
    )
    db.add(message)
    db.commit()
    db.refresh(message)

    return {"data": serialize_message(message), "error": None}
