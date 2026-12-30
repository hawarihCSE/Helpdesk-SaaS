import { useEffect, useMemo, useRef, useState } from "react";
import { apiRequest, formatDhakaDateTime, getInitials } from "../api";

// DESK-02: Allowed status transitions (server enforces the same rule)
const ALLOWED_NEXT_STATUSES = {
  open: ["pending", "resolved"],
  pending: ["open", "resolved"],
  resolved: ["open", "closed"],
  closed: [],
};

export default function AgentDashboard({ token, user, workspace, onLogout, onNavigate }) {
  const [page, setPage] = useState("tickets"); // tickets | thread | agents | saved
  const [view, setView] = useState("mine"); // mine | unassigned | all | overdue
  const [statusFilter, setStatusFilter] = useState(""); // "" | open | pending | resolved | closed
  const [search, setSearch] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const searchInputRef = useRef(null);

  const [tickets, setTickets] = useState([]);
  const [summary, setSummary] = useState(null);
  const [agents, setAgents] = useState([]);
  const [savedReplies, setSavedReplies] = useState([]);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [messages, setMessages] = useState([]);

  const [loading, setLoading] = useState(false);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [error, setError] = useState("");

  // DESK-04: Reply vs Internal note composer
  const [composerMode, setComposerMode] = useState("reply"); // reply | note
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);

  // BASE-05: Owner add agent form
  const [agentName, setAgentName] = useState("");
  const [agentEmail, setAgentEmail] = useState("");
  const [agentPassword, setAgentPassword] = useState("");
  const [agentMsg, setAgentMsg] = useState("");
  const [agentErr, setAgentErr] = useState("");
  const [creatingAgent, setCreatingAgent] = useState(false);

  // DESK-09: Saved replies form
  const [srTitle, setSrTitle] = useState("");
  const [srBody, setSrBody] = useState("");
  const [srMsg, setSrMsg] = useState("");
  const [srErr, setSrErr] = useState("");
  const [savingReply, setSavingReply] = useState(false);

  async function loadAgents() {
    try {
      const data = await apiRequest("/agents", { token });
      setAgents(data);
    } catch {
      // ignore
    }
  }

  async function loadSavedReplies() {
    try {
      const data = await apiRequest("/saved-replies", { token });
      setSavedReplies(data);
    } catch {
      // ignore
    }
  }

  async function loadSummary() {
    try {
      const data = await apiRequest("/tickets/summary", { token });
      setSummary(data);
    } catch {
      // ignore
    }
  }

  async function loadTickets() {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      params.set("view", view);
      if (statusFilter) params.set("status", statusFilter);
      const data = await apiRequest(`/tickets?${params.toString()}`, { token });
      setTickets(data);
      if (selectedTicket) {
        const updated = data.find((t) => t.id === selectedTicket.id);
        if (updated) setSelectedTicket(updated);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    apiRequest("/agents", { token })
      .then((data) => {
        if (active) setAgents(data);
      })
      .catch(() => {});
    apiRequest("/saved-replies", { token })
      .then((data) => {
        if (active) setSavedReplies(data);
      })
      .catch(() => {});
    apiRequest("/tickets/summary", { token })
      .then((data) => {
        if (active) setSummary(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    params.set("view", view);
    if (statusFilter) params.set("status", statusFilter);
    apiRequest(`/tickets?${params.toString()}`, { token })
      .then((data) => {
        if (!active) return;
        setTickets(data);
        setError("");
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, view, statusFilter]);

  useEffect(() => {
    function handleKeyDown(e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const visibleTickets = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return tickets;
    return tickets.filter(
      (t) =>
        String(t.number).includes(q) ||
        t.subject.toLowerCase().includes(q) ||
        t.customer_name.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q)
    );
  }, [tickets, search]);

  async function openTicket(ticket) {
    setSelectedTicket(ticket);
    setComposerMode("reply");
    setDraft("");
    setPage("thread");
    setMobileMenuOpen(false);
    setLoadingMsgs(true);
    setError("");
    try {
      const data = await apiRequest(`/tickets/${ticket.id}/messages`, { token });
      setMessages(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMsgs(false);
    }
  }

  async function handleAssign(ticketId, assigneeId) {
    if (!assigneeId) return;
    setError("");
    try {
      const updated = await apiRequest(`/tickets/${ticketId}/assign`, {
        method: "PATCH",
        token,
        body: { assignee_id: assigneeId },
      });
      if (selectedTicket?.id === ticketId) {
        setSelectedTicket({
          ...selectedTicket,
          assignee_id: updated.assignee_id,
          assignee_name: updated.assignee_name,
        });
      }
      await Promise.all([loadTickets(), loadSummary()]);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleStatusChange(ticketId, newStatus) {
    setError("");
    try {
      const updated = await apiRequest(`/tickets/${ticketId}/status`, {
        method: "PATCH",
        token,
        body: { status: newStatus },
      });
      if (selectedTicket?.id === ticketId) {
        setSelectedTicket({ ...selectedTicket, status: updated.status });
      }
      await Promise.all([loadTickets(), loadSummary()]);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSend(e) {
    e.preventDefault();
    if (!selectedTicket || !draft.trim()) return;
    setSending(true);
    setError("");
    try {
      const created = await apiRequest(`/tickets/${selectedTicket.id}/messages`, {
        method: "POST",
        token,
        body: {
          body: draft.trim(),
          is_internal: composerMode === "note",
        },
      });
      setDraft("");
      setMessages((prev) => [...prev, created]);

      // Refresh ticket so DESK-05 Overdue clears immediately after a public agent reply
      const refreshed = await apiRequest(`/tickets/${selectedTicket.id}`, { token });
      setSelectedTicket(refreshed);
      await Promise.all([loadTickets(), loadSummary()]);
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  }

  async function handleCreateAgent(e) {
    e.preventDefault();
    setAgentMsg("");
    setAgentErr("");
    setCreatingAgent(true);
    try {
      const created = await apiRequest("/agents", {
        method: "POST",
        token,
        body: {
          name: agentName.trim(),
          email: agentEmail.trim(),
          password: agentPassword,
        },
      });
      setAgentName("");
      setAgentEmail("");
      setAgentPassword("");
      setAgentMsg(`Added ${created.name} as an agent.`);
      await loadAgents();
    } catch (err) {
      setAgentErr(err.message);
    } finally {
      setCreatingAgent(false);
    }
  }

  async function handleCreateSavedReply(e) {
    e.preventDefault();
    setSrMsg("");
    setSrErr("");
    setSavingReply(true);
    try {
      const created = await apiRequest("/saved-replies", {
        method: "POST",
        token,
        body: { title: srTitle.trim(), body: srBody.trim() },
      });
      setSrTitle("");
      setSrBody("");
      setSrMsg(`Saved "${created.title}".`);
      await loadSavedReplies();
    } catch (err) {
      setSrErr(err.message);
    } finally {
      setSavingReply(false);
    }
  }

  async function handleDeleteSavedReply(replyId) {
    setSrErr("");
    setSrMsg("");
    try {
      await apiRequest(`/saved-replies/${replyId}`, {
        method: "DELETE",
        token,
      });
      await loadSavedReplies();
    } catch (err) {
      setSrErr(err.message);
    }
  }

  function handleInsertSavedReply(replyId) {
    const picked = savedReplies.find((r) => r.id === replyId);
    if (!picked) return;
    setDraft(picked.body);
  }

  function assigneeLabel(ticket) {
    if (!ticket.assignee_id) return "unassigned";
    if (ticket.assignee_id === user?.id) return "assigned to you";
    return `assigned to ${ticket.assignee_name || "agent"}`;
  }

  function selectQueue(nextView) {
    setView(nextView);
    setPage("tickets");
    setSelectedTicket(null);
    setMobileMenuOpen(false);
  }

  const breadcrumbCurrent =
    page === "thread" && selectedTicket
      ? `Ticket #${selectedTicket.number}`
      : page === "saved"
        ? "Saved Replies"
        : page === "agents"
          ? "Agents"
          : view === "mine"
            ? "My Tickets"
            : view === "unassigned"
              ? "Unassigned"
              : view === "overdue"
                ? "Overdue"
                : "All Tickets";

  return (
    <div className="fm-shell">
      {mobileMenuOpen && (
        <div className="fm-backdrop" onClick={() => setMobileMenuOpen(false)} />
      )}

      {/* Flowmead Minimal Sidebar (#FCFCFD) */}
      <aside className={`fm-side ${mobileMenuOpen ? "open" : ""}`}>
        <div className="fm-side-brand">
          <div className="fm-side-brand-left">
            <svg viewBox="0 0 32 32" width="22" height="22" aria-hidden="true">
              <circle cx="16" cy="16" r="16" fill="#1B48E8" />
              <path
                d="M16 7c3.8 3.6 5.2 7.4 5.2 11.4L16 15.6l-5.2 2.8c0-4 1.4-7.8 5.2-11.4z"
                fill="#fff"
              />
            </svg>
            <div style={{ minWidth: 0 }}>
              <b>Helpdesk</b>
              <div className="fm-side-ws">{workspace?.name || "Workspace"}</div>
            </div>
          </div>
        </div>

        <label className="fm-search" aria-label="Search tickets">
          <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.4">
            <circle cx="7" cy="7" r="4.5" />
            <path d="m10.5 10.5 3 3" />
          </svg>
          <input
            ref={searchInputRef}
            placeholder="Search…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              if (page !== "tickets") setPage("tickets");
            }}
          />
          <kbd>⌘K</kbd>
        </label>

        <small className="fm-side-label">Queue</small>
        <button
          type="button"
          className={`fm-nav-item ${page === "tickets" && view === "mine" ? "on" : ""}`}
          onClick={() => selectQueue("mine")}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round">
              <path d="M2.5 7 8 2.5 13.5 7v6.5h-11z" />
              <path d="M6 11h4" />
            </svg>
            My tickets
          </span>
          {summary && (
            <span style={{ fontSize: 11, color: "var(--text-muted)" }}>{summary.mine}</span>
          )}
        </button>
        <button
          type="button"
          className={`fm-nav-item ${page === "tickets" && view === "unassigned" ? "on" : ""}`}
          onClick={() => selectQueue("unassigned")}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3">
              <circle cx="8" cy="3.5" r="1.8" />
              <circle cx="3.5" cy="12.5" r="1.8" />
              <circle cx="12.5" cy="12.5" r="1.8" />
              <path d="M8 5.3V8M3.5 10.7V8h9v2.7" />
            </svg>
            Unassigned
          </span>
          {summary && (
            <span style={{ fontSize: 11, color: "var(--text-muted)" }}>{summary.unassigned}</span>
          )}
        </button>
        <button
          type="button"
          className={`fm-nav-item ${page === "tickets" && view === "overdue" ? "on" : ""}`}
          onClick={() => selectQueue("overdue")}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="8" cy="8" r="5.5" />
              <path d="M8 5v3.2l2 1.2" />
            </svg>
            Overdue
          </span>
          {summary && (
            <span
              style={{
                fontSize: 11,
                fontWeight: summary.overdue > 0 ? 600 : 400,
                color: summary.overdue > 0 ? "var(--rose)" : "var(--text-muted)",
              }}
            >
              {summary.overdue}
            </span>
          )}
        </button>
        <button
          type="button"
          className={`fm-nav-item ${page === "tickets" && view === "all" ? "on" : ""}`}
          onClick={() => selectQueue("all")}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3">
              <rect x="2.5" y="2.5" width="4.5" height="4.5" rx="1" />
              <rect x="9" y="2.5" width="4.5" height="4.5" rx="1" />
              <rect x="2.5" y="9" width="4.5" height="4.5" rx="1" />
              <rect x="9" y="9" width="4.5" height="4.5" rx="1" />
            </svg>
            All tickets
          </span>
          {summary && (
            <span style={{ fontSize: 11, color: "var(--text-muted)" }}>{summary.all}</span>
          )}
        </button>

        <small className="fm-side-label">Workspace</small>
        <button
          type="button"
          className={`fm-nav-item ${page === "saved" ? "on" : ""}`}
          onClick={() => {
            setPage("saved");
            setMobileMenuOpen(false);
          }}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round">
              <rect x="3" y="2.5" width="10" height="11" rx="1.5" />
              <path d="M5.5 6h5M5.5 9h5" />
            </svg>
            Saved replies
          </span>
          <span style={{ fontSize: 11, color: "var(--text-muted)" }}>{savedReplies.length}</span>
        </button>
        <button
          type="button"
          className={`fm-nav-item ${page === "agents" ? "on" : ""}`}
          onClick={() => {
            setPage("agents");
            setMobileMenuOpen(false);
          }}
        >
          <span className="fm-nav-left">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3">
              <circle cx="8" cy="5.5" r="2.5" />
              <path d="M3 13c.7-2.6 2.7-4 5-4s4.3 1.4 5 4" />
            </svg>
            Agents
          </span>
          <span style={{ fontSize: 11, color: "var(--text-muted)" }}>{agents.length}</span>
        </button>
        {workspace?.slug && (
          <button
            type="button"
            className="fm-nav-item"
            onClick={() => onNavigate(`/support/${workspace.slug}`)}
          >
            <span className="fm-nav-left">
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3">
                <path d="M6 3H3v10h10v-3M9 3h4v4M13 3 7.5 8.5" />
              </svg>
              Portal ↗
            </span>
          </button>
        )}

        <div className="fm-side-foot">
          <div className="fm-user-row">
            <span className="avatar-circle cobalt">{getInitials(user?.name)}</span>
            <div style={{ minWidth: 0 }}>
              <div className="fm-user-name">{user?.name}</div>
              <div className="fm-user-role">{user?.role}</div>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-outline btn-full"
            style={{ height: 32, borderRadius: 99, fontSize: 12 }}
            onClick={onLogout}
          >
            Log out
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="fm-main">
        {/* Floating White Top Breadcrumb Bar */}
        <header className="fm-topbar">
          <button
            type="button"
            className="ib mobile-only"
            aria-label="Open menu"
            onClick={() => setMobileMenuOpen(true)}
          >
            ☰
          </button>
          <span>{workspace?.name || "Helpdesk"}</span>
          <span>/</span>
          <b>{breadcrumbCurrent}</b>

          <div className="fm-topbar-right">
            <button
              type="button"
              className="ib"
              title="Refresh"
              aria-label="Refresh"
              onClick={() => {
                loadTickets();
                loadSummary();
                loadAgents();
                loadSavedReplies();
              }}
            >
              <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
                <path d="M13 8a5 5 0 1 1-1.5-3.6L13 6" />
                <path d="M13 2.5V6h-3.5" />
              </svg>
            </button>
            <span className="avatar-circle cobalt" title={`${user?.name} (${user?.role})`}>
              {getInitials(user?.name)}
            </span>
          </div>
        </header>

        {/* Workspace Dot-Grid Canvas */}
        <main className="fm-work dot-canvas">
          {error && (
            <div className="alert-error" style={{ marginBottom: 14 }}>
              {error}
            </div>
          )}

          {/* View: Ticket Conversation */}
          {page === "thread" && selectedTicket && (
            <div className="fm-thread">
              <div className="fm-convo-bar">
                <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                  <button
                    type="button"
                    className="pillb"
                    onClick={() => {
                      setPage("tickets");
                      setSelectedTicket(null);
                      setMessages([]);
                    }}
                  >
                    ← Tickets
                  </button>
                  <em className="draft-tag">#{selectedTicket.number}</em>
                  <span className={`badge badge-${selectedTicket.status}`}>
                    {selectedTicket.status}
                  </span>
                  {selectedTicket.is_overdue && (
                    <span className="badge badge-overdue">Overdue</span>
                  )}
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <select
                    className="select-pill"
                    value={selectedTicket.assignee_id || ""}
                    onChange={(e) => handleAssign(selectedTicket.id, e.target.value)}
                    aria-label="Assign agent"
                  >
                    <option value="">Unassigned</option>
                    {agents.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} ({a.role})
                      </option>
                    ))}
                  </select>

                  <span className="fm-sep" />

                  {(ALLOWED_NEXT_STATUSES[selectedTicket.status] || []).map((st, idx, arr) => (
                    <button
                      key={st}
                      type="button"
                      className={`pillb ${idx === arr.length - 1 ? "k" : ""}`}
                      style={{ textTransform: "capitalize" }}
                      onClick={() => handleStatusChange(selectedTicket.id, st)}
                    >
                      Mark {st}
                    </button>
                  ))}
                </div>
              </div>

              <div className="fm-card fm-card-pad" style={{ paddingBottom: 16 }}>
                <h2 className="fm-convo-title">{selectedTicket.subject}</h2>
                <div className="fm-convo-meta">
                  {selectedTicket.customer_name} · {selectedTicket.category} ·{" "}
                  {selectedTicket.priority} priority · opened{" "}
                  {formatDhakaDateTime(selectedTicket.created_at)}
                </div>
                {selectedTicket.rating && (
                  <div className="fm-rating-chip">
                    <span>
                      {"★".repeat(selectedTicket.rating.stars)}
                      {"☆".repeat(5 - selectedTicket.rating.stars)} ({selectedTicket.rating.stars}/5)
                    </span>
                    {selectedTicket.rating.comment && (
                      <span>— &ldquo;{selectedTicket.rating.comment}&rdquo;</span>
                    )}
                  </div>
                )}
              </div>

              {/* Opening customer message */}
              <div className="fm-node left">
                <div className="fm-node-head">
                  {selectedTicket.customer_name}
                  <span>{formatDhakaDateTime(selectedTicket.created_at)}</span>
                </div>
                <div className="fm-node-body">{selectedTicket.description}</div>
              </div>

              {loadingMsgs ? (
                <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                  Loading conversation…
                </div>
              ) : (
                messages.map((m) => {
                  if (m.is_internal) {
                    return (
                      <div key={m.id} className="fm-node note">
                        <div className="fm-node-head">
                          Internal note · team only · {m.author_name}
                          <span>{formatDhakaDateTime(m.created_at)}</span>
                        </div>
                        <div className="fm-node-body">{m.body}</div>
                      </div>
                    );
                  }

                  const isAgent = m.author_role === "owner" || m.author_role === "agent";
                  return (
                    <div key={m.id} className={`fm-node ${isAgent ? "right" : "left"}`}>
                      <div className="fm-node-head">
                        {m.author_name}
                        <span>{formatDhakaDateTime(m.created_at)}</span>
                      </div>
                      <div className="fm-node-body">{m.body}</div>
                    </div>
                  );
                })
              )}

              {/* Composer (DESK-04 & DESK-09) */}
              <form
                onSubmit={handleSend}
                className={`fm-composer ${composerMode === "note" ? "note-mode" : ""}`}
              >
                <div className="fm-composer-top">
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className={`pillb ${composerMode === "reply" ? "blue" : ""}`}
                      onClick={() => setComposerMode("reply")}
                    >
                      Reply
                    </button>
                    <button
                      type="button"
                      className={`pillb ${composerMode === "note" ? "amber" : ""}`}
                      onClick={() => setComposerMode("note")}
                    >
                      Internal note
                    </button>
                  </div>

                  {composerMode === "reply" &&
                    selectedTicket.status !== "closed" &&
                    savedReplies.length > 0 && (
                      <select
                        className="select-pill"
                        value=""
                        onChange={(e) => handleInsertSavedReply(e.target.value)}
                        aria-label="Insert saved reply"
                      >
                        <option value="">Insert saved reply…</option>
                        {savedReplies.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.title}
                          </option>
                        ))}
                      </select>
                    )}
                </div>

                <textarea
                  rows={3}
                  className="textarea"
                  placeholder={
                    selectedTicket.status === "closed" && composerMode === "reply"
                      ? "This ticket is Closed and cannot receive public replies."
                      : composerMode === "note"
                        ? "Write a private note only your team can see…"
                        : "Write a reply…"
                  }
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  disabled={
                    sending ||
                    (selectedTicket.status === "closed" && composerMode === "reply")
                  }
                />

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                    {composerMode === "note"
                      ? "Server blocks internal notes from customer APIs"
                      : "Visible to customer · Asia/Dhaka timestamps"}
                  </span>
                  <button
                    type="submit"
                    className={`pillb ${composerMode === "note" ? "amber" : "k"}`}
                    style={{ height: 32, padding: "0 16px" }}
                    disabled={
                      sending ||
                      !draft.trim() ||
                      (selectedTicket.status === "closed" && composerMode === "reply")
                    }
                  >
                    {sending
                      ? "Sending…"
                      : composerMode === "note"
                        ? "Save note"
                        : "Send reply"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* View: Saved Replies (DESK-09) */}
          {page === "saved" && (
            <>
              <div className="fm-page-head">
                <div>
                  <h1 className="fm-page-title">Saved replies</h1>
                  <p className="fm-page-sub">
                    Reusable answers agents can insert and customize before sending.
                  </p>
                </div>
              </div>

              <div className="fm-two-col">
                <div className="fm-card fm-card-pad">
                  {savedReplies.length === 0 ? (
                    <p style={{ color: "var(--text-muted)", fontSize: 13 }}>
                      No saved replies yet. Create one on the right to speed up repetitive answers.
                    </p>
                  ) : (
                    savedReplies.map((r) => (
                      <div key={r.id} className="fm-row-item">
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 600, fontSize: 13.5 }}>{r.title}</div>
                          <div
                            style={{
                              fontSize: 13,
                              color: "var(--text-secondary)",
                              marginTop: 4,
                              whiteSpace: "pre-wrap",
                            }}
                          >
                            {r.body}
                          </div>
                        </div>
                        <button
                          type="button"
                          className="pillb"
                          onClick={() => handleDeleteSavedReply(r.id)}
                        >
                          Delete
                        </button>
                      </div>
                    ))
                  )}
                </div>

                <div className="fm-card fm-card-pad">
                  <h2 style={{ fontSize: 22, marginBottom: 14 }}>New template</h2>
                  <form onSubmit={handleCreateSavedReply} className="form-stack">
                    <div className="field">
                      <label htmlFor="sr-title">Title</label>
                      <input
                        id="sr-title"
                        className="input"
                        placeholder="Router restart steps"
                        value={srTitle}
                        onChange={(e) => setSrTitle(e.target.value)}
                        required
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="sr-body">Reply body</label>
                      <textarea
                        id="sr-body"
                        rows={4}
                        className="textarea"
                        placeholder="Please turn off your router for 30 seconds…"
                        value={srBody}
                        onChange={(e) => setSrBody(e.target.value)}
                        required
                      />
                    </div>
                    {srErr && <div className="alert-error">{srErr}</div>}
                    {srMsg && <div className="alert-success">{srMsg}</div>}
                    <button type="submit" className="btn btn-ink btn-full" disabled={savingReply}>
                      {savingReply ? "Saving…" : "Save template"}
                    </button>
                  </form>
                </div>
              </div>
            </>
          )}

          {/* View: Agents (BASE-05) */}
          {page === "agents" && (
            <>
              <div className="fm-page-head">
                <div>
                  <h1 className="fm-page-title">Team &amp; agents</h1>
                  <p className="fm-page-sub">
                    Workspace <b>{workspace?.name}</b> · portal at{" "}
                    <code>/support/{workspace?.slug}</code>
                  </p>
                </div>
              </div>

              <div className="fm-two-col">
                <div className="fm-card fm-card-pad">
                  {agents.map((a) => (
                    <div key={a.id} className="fm-row-item" style={{ alignItems: "center" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <span className={`avatar-circle ${a.role === "owner" ? "cobalt" : "amber"}`}>
                          {getInitials(a.name)}
                        </span>
                        <div>
                          <div style={{ fontWeight: 500, fontSize: 13.5 }}>{a.name}</div>
                          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{a.email}</div>
                        </div>
                      </div>
                      <span className={`badge ${a.role === "owner" ? "badge-open" : "badge-closed"}`}>
                        {a.role}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="fm-card fm-card-pad">
                  <h2 style={{ fontSize: 22, marginBottom: 14 }}>Add agent</h2>
                  {user?.role === "owner" ? (
                    <form onSubmit={handleCreateAgent} className="form-stack">
                      <div className="field">
                        <label htmlFor="ag-name">Name</label>
                        <input
                          id="ag-name"
                          className="input"
                          value={agentName}
                          onChange={(e) => setAgentName(e.target.value)}
                          required
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="ag-email">Email</label>
                        <input
                          id="ag-email"
                          type="email"
                          className="input"
                          value={agentEmail}
                          onChange={(e) => setAgentEmail(e.target.value)}
                          required
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="ag-pass">Password</label>
                        <input
                          id="ag-pass"
                          type="password"
                          className="input"
                          minLength={6}
                          value={agentPassword}
                          onChange={(e) => setAgentPassword(e.target.value)}
                          required
                        />
                      </div>
                      {agentErr && <div className="alert-error">{agentErr}</div>}
                      {agentMsg && <div className="alert-success">{agentMsg}</div>}
                      <button type="submit" className="btn btn-ink btn-full" disabled={creatingAgent}>
                        {creatingAgent ? "Adding…" : "Add agent"}
                      </button>
                    </form>
                  ) : (
                    <p style={{ fontSize: 13, color: "var(--text-muted)" }}>
                      Only the workspace <b>Owner</b> can add agents (server returns <code>403</code> for other roles).
                    </p>
                  )}
                </div>
              </div>
            </>
          )}

          {/* View: Tickets List (DESK-06) */}
          {page === "tickets" && (
            <>
              <div className="fm-page-head">
                <div>
                  <h1 className="fm-page-title">Tickets</h1>
                  <p className="fm-page-sub">
                    {visibleTickets.length} {visibleTickets.length === 1 ? "ticket" : "tickets"} in{" "}
                    {breadcrumbCurrent.toLowerCase()}
                  </p>
                </div>
              </div>

              <div className="fm-card">
                <div className="fm-toolbar">
                  <div className="fm-toolbar-left">
                    {[
                      { key: "mine", label: "My tickets" },
                      { key: "unassigned", label: "Unassigned" },
                      { key: "overdue", label: "Overdue" },
                      { key: "all", label: "All" },
                    ].map((tab) => (
                      <button
                        key={tab.key}
                        type="button"
                        className={`pillb ${view === tab.key ? "k" : ""}`}
                        onClick={() => setView(tab.key)}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>

                  <select
                    className="select-pill"
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    aria-label="Filter by status"
                  >
                    <option value="">Status: any</option>
                    <option value="open">Open</option>
                    <option value="pending">Pending</option>
                    <option value="resolved">Resolved</option>
                    <option value="closed">Closed</option>
                  </select>
                </div>

                {loading ? (
                  <div className="fm-card-pad" style={{ color: "var(--text-muted)", fontSize: 13 }}>
                    Loading tickets…
                  </div>
                ) : visibleTickets.length === 0 ? (
                  <div className="fm-card-pad" style={{ color: "var(--text-muted)", fontSize: 13 }}>
                    No tickets match this queue or filter.
                  </div>
                ) : (
                  <div className="fm-ticket-list">
                    {visibleTickets.map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        className="fm-ticket-row"
                        onClick={() => openTicket(t)}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div className="fm-ticket-title-row">
                            <span className="fm-ticket-num">#{t.number}</span>
                            <span className="fm-ticket-subject">{t.subject}</span>
                          </div>
                          <div className="fm-ticket-meta">
                            {t.customer_name} · {assigneeLabel(t)} · {t.category} ·{" "}
                            {formatDhakaDateTime(t.updated_at || t.created_at)}
                          </div>
                        </div>

                        <div className="fm-ticket-badges">
                          {t.is_overdue && <span className="badge badge-overdue">Overdue</span>}
                          <span className={`badge badge-${t.status}`}>{t.status}</span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
