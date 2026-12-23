# Team Delta — Helpdesk-SaaS Test Plan (`BASE-12`)

Owner: **Rafid Samnan**  
Project: I2 · Helpdesk and Ticketing SaaS

Use this checklist for both automated (`pytest`) and live-copy manual checks before the final demo.

| # | Check (from Team Delta Guide §4) | Owner | How to Verify | Expected Result | Status |
|---|----------------------------------|-------|---------------|-----------------|--------|
| 1 | Customer API never returns internal notes (`DESK-04`) | Rafid Samnan | `pytest backend/tests/test_desk04_messages.py` + `GET /api/v1/portal/tickets/{id}/messages` | Only `is_internal: false` messages returned; note text absent from response | Automated ✅ |
| 2 | Customer cannot call agent message endpoints (`DESK-04`, `BASE-05`) | Rafid Samnan | `GET/POST /api/v1/tickets/{id}/messages` with customer token | `403 Forbidden` | Automated ✅ |
| 3 | Customer cannot force `is_internal: true` (`DESK-04`) | Rafid Samnan | `POST /api/v1/portal/tickets/{id}/messages` with `is_internal: true` | Saved and returned with `is_internal: false` | Automated ✅ |
| 4 | Ticket with no agent reply after 24h shows Overdue (`DESK-05`) | Rafid Samnan | `pytest backend/tests/test_desk05_overdue.py` + `GET /api/v1/tickets` | `is_overdue: true` after 24h UTC; internal note & customer reply do NOT clear it | Automated ✅ |
| 5 | Agent public reply clears Overdue flag (`DESK-05`) | Rafid Samnan | `POST /api/v1/tickets/{id}/messages` (`is_internal: false`), then `GET /api/v1/tickets/{id}` | `is_overdue: false` | Automated ✅ |
| 6 | Multi-tenant isolation (`BASE-04`) | All three | Call `/api/v1/tickets/{id}` or `/messages` from another workspace token | `404 Not Found` | Automated ✅ |
| 7 | Customer cannot access another customer's ticket (`BASE-05`, `DESK-01`) | Ritu & Hawarih | Call `/api/v1/portal/tickets/{id}/messages` as Customer B for Customer A's ticket | `404 Not Found` | Automated ✅ |
| 8 | End-to-end main flow (`BASE-12`) | Rafid Samnan | `pytest backend/tests/test_base12_e2e.py` | Owner → Agent → Customer → Ticket → Note + Reply → Customer sees reply only & Overdue clears | Automated ✅ |
| 9 | Closed ticket cannot be reopened (`DESK-02`) | Hawarih | Call status update API on a `closed` ticket | Refused by server (`400`/`422`) | Pending (Hawarih branch) |
| 10 | Customer cannot assign a ticket (`DESK-03`, `BASE-05`) | Hawarih | Call assign API with customer token | `403 Forbidden` | Pending (Hawarih branch) |
| 11 | Portal works on a 375 px phone (`DESK-01`, `DESK-04`) | Ritu | Open live portal at 375 px viewport | No horizontal overflow; forms and messages readable | Pending (live check) |

## Running Automated Tests Locally

```bash
cd backend
source .venv/Scripts/activate
pytest -v
```
