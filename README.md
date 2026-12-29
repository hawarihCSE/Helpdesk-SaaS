# Team Delta — Helpdesk SaaS (Project I2)

A multi-tenant Helpdesk & Ticketing SaaS built with **FastAPI**, **SQLAlchemy**, **SQLite**, and **React (Vite)**.

## Features Implemented
- **BASE-01 / BASE-02 / BASE-04:** JWT authentication, company workspace signup (`slug`), consistent `{"data", "error"}` response wrapper, and strict multi-tenant data isolation (`workspace_id` from session only; cross-workspace records return `404`).
- **BASE-05:** Role-based access control (`owner`, `agent`, `customer`), owner-only agent creation (`403` otherwise), and customer portal signup at `/support/{slug}`.
- **DESK-01:** Mobile-first (`375px` ready) customer portal with **New ticket** form and **My tickets** list.
- **DESK-02:** Server-enforced ticket status state machine (`open` → `pending`/`resolved`, `pending` → `open`/`resolved`, `resolved` → `open`/`closed`, `closed` immutable). Customer replies on `pending`/`resolved` automatically reopen to `open`.
- **DESK-03:** Agent/owner ticket assignment (`PATCH /api/v1/tickets/{id}/assign`).
- **DESK-04:** Shared `messages` table with `is_internal` flag. Agents can toggle between **Reply** and **Internal note** (visually distinct amber dashed card). Customer API (`GET /api/v1/portal/tickets/{id}/messages` and `GET /api/v1/tickets/{id}/messages`) strictly filters out internal notes on the server.
- **DESK-05:** Computed `is_overdue` flag (never stored): `true` when no public agent reply exists more than 24 hours after UTC `created_at`. Internal notes do not clear Overdue.
- **DESK-06:** Simple Agent workspace (`Tickets` screen with `My tickets`, `Unassigned`, `All`, and `Status: any` filter) plus ticket conversation screen, `Agents` management, and `Asia/Dhaka` timestamp display.
- **DESK-08 (Should):** Resolved tickets auto-close to `closed` after 3 days (`resolved_at`) with no customer reply after resolution.
- **DESK-09 (Should):** Saved replies (`GET`/`POST`/`DELETE /api/v1/saved-replies`) — agents manage templates and insert/edit them before sending a reply.
- **DESK-10 (Should):** Customers can submit a 1–5 star rating and optional comment (`POST /api/v1/portal/tickets/{id}/rating`) once a ticket is `resolved` or `closed` (one rating per ticket).
- **BASE-11 (Should):** Idempotent demo data seeding (`backend/seed.py`).
- **BASE-12:** Automated pytest suite (13 tests) covering isolation, RBAC, Overdue logic, state machine rules, privacy, auto-close, saved replies, ratings, and end-to-end flow.

## Local Setup

### 1. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed.py
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Run Backend Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

### 3. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
- **Agent Workspace:** `http://localhost:5173/`
- **Demo Customer Portal:** `http://localhost:5173/support/dhakanet`
- **Demo Accounts:** See `backend/seed.py` for the local `dhakanet` demo emails (`owner`, `agent`, `customer`) and demo password.

## Out of Scope (10-Day Version)
Attachments, automatic assignment, emails, reports, labels, merge/snooze/escalate workflows are intentionally left out per the Team Delta project guide.
