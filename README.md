# Team Delta — Helpdesk SaaS (Project 12)

A multi-tenant Helpdesk SaaS application built with **FastAPI**, **SQLAlchemy**, **SQLite**, and **React (Vite)**.

## Features Implemented
- **BASE-01 / BASE-02 / BASE-04:** JWT authentication, company workspace creation (`slug`), and strict multi-tenant data isolation.
- **BASE-05:** Role-based access control (`owner`, `agent`, `customer`), agent creation, and customer portal signup (`/api/v1/portal/{slug}/signup`).
- **DESK-02:** Server-enforced ticket status transitions (`open` → `pending`/`resolved`, `pending` → `open`/`resolved`, `resolved` → `open`/`closed`, `closed` immutable).
- **DESK-03:** Agent/owner ticket assignment (`PATCH /api/v1/tickets/{id}/assign`).
- **DESK-06:** Agent dashboard with `My tickets`, `Unassigned`, and `All` views plus status filtering.
- **BASE-11:** One-command demo data seeding (`seed.py`).

## Local Setup

### Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed.py
uvicorn main:app --reload