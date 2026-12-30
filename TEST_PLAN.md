# Team Delta — Test Plan (`BASE-12`)

Run every check below on your **local copy** before opening a PR and again on the **live deployed copy** (`BASE-13`) before the final demo.

---

## 1. Automated Checks

### Backend (`backend/`)
```powershell
.\.venv\Scripts\pytest.exe -v
```
Expected: **13 passed**.

| Requirement | Test | What it proves |
| --- | --- | --- |
| `BASE-04` | `test_helpdesk.py::test_cross_workspace_returns_404` | Company B gets `404` for Company A's ticket, messages, user, and status changes |
| `BASE-05` | `test_helpdesk.py::test_rbac_and_customer_ticket_isolation` | Customer gets `404` on another customer's ticket and `403` on agent/owner actions; agent gets `403` when creating agents |
| `DESK-02` | `test_state_machine.py::*` | All allowed transitions pass; `open→closed`, `pending→closed`, `resolved→pending`, and all `closed→*` transitions are refused |
| `DESK-02`, `DESK-03` | `test_tickets_api.py::test_desk_02_and_desk_03_flow` | End-to-end API status transition and manual ticket assignment |
| `DESK-04`, `BASE-12` | `test_helpdesk.py::test_end_to_end_main_flow_and_privacy` | Customer signs up → opens ticket → Owner assigns → Agent adds internal note + public reply → Customer sees reply only → Customer reply reopens `pending` → Resolve → Close → `closed→open` refused |
| `DESK-05` | `test_helpdesk.py::test_overdue_flag_computed_on_read` | Overdue is `true` after 24h UTC with no public reply, stays `true` after an internal note, turns `false` after a public reply |
| `DESK-06` | `test_tickets_api.py::test_desk_06_agent_lists_and_customer_isolation` | `My tickets`, `Unassigned`, `All`, status filter, and customer isolation |
| `DESK-08` | `test_helpdesk.py::test_desk_08_auto_close_resolved_after_3_days` | Resolved ≥3 days with no customer reply auto-closes per workspace; recently-resolved old ticket stays `resolved` |
| `DESK-09` | `test_helpdesk.py::test_desk_09_saved_replies` | Agent-only (`403` for customers), workspace-isolated (`404`), template stays unchanged after editing/sending |
| `DESK-10` | `test_helpdesk.py::test_desk_10_ticket_rating` | Customer-only (`403` for agents), own ticket (`404`), `resolved`/`closed` only, stars `1–5`, no duplicate rating |

### Frontend (`frontend/`)
```powershell
npm run lint
npm run build
```
Expected: **0 errors, 0 warnings** on lint and a clean `dist/` production bundle.

---

## 2. Check Before the Demo (PDF p. 9 Checklist)

Use the seeded **DhakaNet Support** accounts (`owner@dhakanet.demo`, `rafid@dhakanet.demo`, `nusrat@customer.demo`, `imran@customer.demo` — password is `DEMO_PASSWORD` in `backend/seed.py`).

| # | Check | Owner | Steps | Expected Result | Local | Live |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Whole ticket lifecycle | All three | Sign up customer at `/support/dhakanet` → open ticket → Owner assigns to agent → agent adds internal note + public reply → customer opens ticket → agent marks `Resolved` → `Closed` | Customer sees reply, **never** the note; ticket ends `Closed` | [ ] | [ ] |
| 2 | Cross-company isolation (`BASE-04`) | All three | Sign up a second company at `/` → call `GET /api/v1/tickets/{dhakanet_ticket_id}` with its token | Returns `404` | [ ] | [ ] |
| 3 | Internal note privacy (`DESK-04`) | Rafid | Open DevTools **Network** tab as customer on `/support/dhakanet` → open ticket `#1042` → inspect `GET /api/v1/portal/tickets/{id}/messages` response JSON | Zero objects with `is_internal: true`; note text is absent from the raw JSON response | [ ] | [ ] |
| 4 | Overdue flag (`DESK-05`) | Rafid | Log in as Owner/Agent → check ticket `#1042` (opened >24h ago with note only) → send a public reply | Shows red `Overdue` pill before reply; clears immediately after public reply | [ ] | [ ] |
| 5 | End-to-end test (`BASE-12`) | Rafid | Run `pytest -v` in `backend/` | `test_end_to_end_main_flow_and_privacy` passes | [ ] | [ ] |
| 6 | Closed ticket is final (`DESK-02`) | Hawarih | Call `PATCH /api/v1/tickets/{closed_id}/status` with `{"status": "open"}` as agent/owner | Returns `400` with `{"data": null, "error": "..."}` | [ ] | [ ] |
| 7 | Role check on assign (`BASE-05`) | Hawarih | Call `PATCH /api/v1/tickets/{id}/assign` with a **customer** token | Returns `403` | [ ] | [ ] |
| 8 | Customer isolation (`BASE-05`, `DESK-01`) | Ritu | Log in as `imran@customer.demo` → request `GET /api/v1/tickets/{nusrat_ticket_id}` | Returns `404` | [ ] | [ ] |
| 9 | Mobile portal at `375px` | Ritu | Open DevTools Device Toolbar (`375 × 812`) on `/support/dhakanet` → check Sign in, `My tickets`, `New ticket`, and `Conversation` | Fits cleanly with no horizontal scrolling and usable buttons | [ ] | [ ] |

---

## 3. Optional Should Features Check

- **`DESK-08` (Auto-close):** Automated test passes; `resolved` tickets ≥3 days past `resolved_at` with no customer reply become `closed` on next read.
- **`DESK-09` (Saved replies):** Create a template in **Saved replies**, open a ticket **Reply**, choose it from **Insert saved reply…**, edit a line, send—confirm the original template did not change.
- **`DESK-10` (Rating):** Open a `resolved` or `closed` ticket as its customer on `/support/dhakanet`, submit 1–5 stars + comment, confirm it appears read-only for the customer and inside the ticket header for the agent.

---

## 4. Environment Notes

- **Live API URL (`BASE-13`):** `<add deployed backend URL>`
- **Live Frontend URL (`BASE-13`):** `<add deployed frontend URL>`
- Set `JWT_SECRET` (32+ random characters) and `DATABASE_URL` as environment variables on the host—never commit `.env`.
- Set `VITE_API_BASE` on the frontend host to `https://<your-backend>/api/v1`.
