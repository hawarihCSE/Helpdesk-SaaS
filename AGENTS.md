# Team Delta — Helpdesk SaaS

## Context
- **Program:** OnTek Horizon Intern Program (10-day version). I learn by building.
- **Project:** 12, a multi-tenant Helpdesk & Ticketing SaaS. Many companies sign up to one app; each company is a workspace.
- **Team:** Team Delta
- **My Role (Hawarih):** Shared auth & workspaces (`BASE-01`, `BASE-02`, `BASE-04`, `BASE-13`), agents & customer portal signup + RBAC (`BASE-05`), ticket status state machine (`DESK-02`), manual ticket assignment (`DESK-03`), agent ticket lists (`DESK-06`), demo seed (`BASE-11`), and auto-close rule (`DESK-08`).
- **Stack:** Python 3.11+ (FastAPI), React (Vite + Tailwind CSS), PostgreSQL, pytest

## Strict Engineering Rules
1. **Multi-Tenancy (`BASE-04`):** Every table holding company data (`users`, `tickets`, `messages`) has `workspace_id`. Every query MUST filter by `workspace_id` taken strictly from the logged-in session—never from the request body, query string, or URL params.
2. **Error Codes (`BASE-04`, `BASE-05`):**
   - A record from another workspace returns `404`.
   - A customer requesting another customer's ticket returns `404`.
   - An action the user's role is not allowed to perform returns `403`. The server checks roles on every request.
3. **Portal Routing:** The customer portal resolves the company from the `slug` in the URL (`/support/{slug}`).
4. **Status State Machine (`DESK-02`):** Enforce allowed transitions on the server only:
   - `Open` -> `Pending` or `Resolved`
   - `Pending` -> `Open` or `Resolved`
   - `Resolved` -> `Open` or `Closed`
   - `Closed` -> Final (refuse all changes)
5. **Timezones:** Store all timestamps in UTC; display them in `Asia/Dhaka`.
6. **Data Integrity:** Never hard-delete a record that other records point to.
7. **API Design:** All API routes use plural nouns under `/api/v1` with one consistent response wrapper.
8. **Secrets:** Never open, read, log, or print `.env` files, API keys, passwords, or real customer data.

## How to Work With Me (Agent Mode Rules)
- **Plan First:** Before changing any file, show your plan (which files you will change, what you will change, and why). Wait until I say `ok`.
- **Small Steps:** Stop after each step and explain what you did. Do not move on until I confirm I understand.
- **Explain Commands:** Before running any terminal command, explain what it does and what it will change in the project. Wait for my approval.
- **Scope Control:** Work strictly on one Requirement ID per session. Suggest the simplest solution that fits our 10-day timeline, and do not add unapproved libraries.
- **Teach First:** Explain new concepts with a real-world example before writing code, and ask me questions to check my understanding.
