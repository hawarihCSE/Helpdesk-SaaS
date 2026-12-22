from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import Workspace, User, Ticket
from state_machine import validate_transition, InvalidStatusTransitionError
from auth import hash_password, verify_password, create_access_token, get_current_user, require_roles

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
    priority: str = "medium"

class UpdateTicketStatusRequest(BaseModel):
    status: str

@app.post("/api/v1/tickets", status_code=201)
def create_ticket(
    req: CreateTicketRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = Ticket(
        workspace_id=current_user.workspace_id,
        customer_id=current_user.id,
        subject=req.subject.strip(),
        description=req.description.strip(),
        priority=req.priority.lower().strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {
        "data": {
            "id": ticket.id,
            "subject": ticket.subject,
            "description": ticket.description,
            "status": ticket.status,
            "priority": ticket.priority,
            "customer_id": ticket.customer_id,
        },
        "error": None,
    }

@app.get("/api/v1/tickets")
def list_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Ticket).filter(Ticket.workspace_id == current_user.workspace_id)
    if current_user.role == "customer":
        query = query.filter(Ticket.customer_id == current_user.id)

    tickets = query.all()
    return {
        "data": [
            {
                "id": t.id,
                "subject": t.subject,
                "status": t.status,
                "priority": t.priority,
                "customer_id": t.customer_id,
            }
            for t in tickets
        ],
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
        "data": {"id": ticket.id, "status": ticket.status},
        "error": None,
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