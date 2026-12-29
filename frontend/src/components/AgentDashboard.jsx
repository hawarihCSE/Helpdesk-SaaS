import { useEffect, useState } from "react";
import { apiRequest, formatDhakaDateTime } from "../api";

// DESK-02: Allowed status transitions (server enforces the same rule)
const ALLOWED_NEXT_STATUSES = {
  open: ["pending", "resolved"],
  pending: ["open", "resolved"],
  resolved: ["open", "closed"],
  closed: [],
};

export default function AgentDashboard({ token, user, workspace, onLogout, onNavigate }) {
  const [page, setPage] = useState("tickets"); // tickets | thread | agents | saved
  const [view, setView] = useState("mine"); // mine | unassigned | all
  const [statusFilter, setStatusFilter] = useState(""); // "" | open | pending | resolved | closed

  const [tickets, setTickets] = useState([]);
  const [agents, setAgents] = useState([]);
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

  // DESK-09: Saved replies state
  const [savedReplies, setSavedReplies] = useState([]);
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

  async function openTicket(ticket) {
    setSelectedTicket(ticket);
    setComposerMode("reply");
    setDraft("");
    setPage("thread");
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

  async function loadSavedReplies() {
    try {
      const data = await apiRequest("/saved-replies", { token });
      setSavedReplies(data);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    let active = true;
    apiRequest("/agents", { token })
      .then((data) => {
        if (active) setAgents(data);
      })
      .catch(() => {
        // ignore
      });
    apiRequest("/saved-replies", { token })
      .then((data) => {
        if (active) setSavedReplies(data);
      })
      .catch(() => {
        // ignore
      });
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
      await loadTickets();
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
      await loadTickets();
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
      await loadTickets();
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

  // Screen: Agent Conversation (PDF p. 7 & p. 19)
  if (page === "thread" && selectedTicket) {
    const nextStatuses = ALLOWED_NEXT_STATUSES[selectedTicket.status] || [];
    const replyLocked =
      selectedTicket.status === "closed" && composerMode === "reply";

    return (
      <div className="convo-shell">
        <div className="panel">
          <div className="blue-header">
            <div className="blue-header-left">
              <button
                type="button"
                className="header-back-btn"
                onClick={() => {
                  setPage("tickets");
                  setSelectedTicket(null);
                  setMessages([]);
                }}
              >
                ← Back
              </button>
              <span className="blue-header-title">Ticket #{selectedTicket.number}</span>
            </div>
            <span className="blue-header-meta">Agent</span>
          </div>

          <div className="convo-controls">
            <div className="convo-controls-row">
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                {selectedTicket.is_overdue && (
                  <span className="badge badge-overdue">Overdue</span>
                )}
                <span className={`badge badge-${selectedTicket.status}`}>
                  {selectedTicket.status}
                </span>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <select
                  className="select"
                  style={{ width: "auto", padding: "5px 8px", fontSize: 12.5 }}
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

                {nextStatuses.map((st) => (
                  <button
                    key={st}
                    type="button"
                    className="btn btn-outline"
                    style={{ padding: "5px 10px", fontSize: 12, textTransform: "capitalize" }}
                    onClick={() => handleStatusChange(selectedTicket.id, st)}
                  >
                    Mark {st}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <h2 className="convo-subject">{selectedTicket.subject}</h2>
              <div className="convo-meta">
                {selectedTicket.customer_name} · {selectedTicket.category} ·{" "}
                {selectedTicket.priority} priority ·{" "}
                {formatDhakaDateTime(selectedTicket.created_at)}
              </div>
              {selectedTicket.rating && (
                <div
                  style={{
                    marginTop: 6,
                    fontSize: 12.5,
                    color: "#92400e",
                    background: "#fef3c7",
                    padding: "5px 10px",
                    borderRadius: 6,
                    display: "inline-block",
                  }}
                >
                  Customer rating:{" "}
                  <strong>
                    {"★".repeat(selectedTicket.rating.stars)}
                    {"☆".repeat(5 - selectedTicket.rating.stars)} ({selectedTicket.rating.stars}/5)
                  </strong>
                  {selectedTicket.rating.comment ? ` — "${selectedTicket.rating.comment}"` : ""}
                </div>
              )}
            </div>

            {error && <div className="alert-error">{error}</div>}
          </div>

          <div className="convo-messages">
            {/* Opening customer message */}
            <div className="bubble-wrap left">
              <div className="bubble-meta">
                {selectedTicket.customer_name} · {formatDhakaDateTime(selectedTicket.created_at)}
              </div>
              <div className="bubble bubble-white">{selectedTicket.description}</div>
            </div>

            {loadingMsgs ? (
              <div className="convo-meta">Loading messages...</div>
            ) : (
              messages.map((m) => {
                if (m.is_internal) {
                  return (
                    <div key={m.id} className="bubble-wrap note">
                      <div className="bubble bubble-note">
                        <strong>Note:</strong> {m.body}
                        <div className="bubble-meta" style={{ marginTop: 4, color: "#92400e" }}>
                          Internal note · {m.author_name} · {formatDhakaDateTime(m.created_at)}
                        </div>
                      </div>
                    </div>
                  );
                }

                const isAgent = m.author_role === "owner" || m.author_role === "agent";
                return (
                  <div key={m.id} className={`bubble-wrap ${isAgent ? "right" : "left"}`}>
                    <div className="bubble-meta">
                      {m.author_name} · {formatDhakaDateTime(m.created_at)}
                    </div>
                    <div className={`bubble ${isAgent ? "bubble-blue" : "bubble-white"}`}>
                      {m.body}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          <form
            onSubmit={handleSend}
            className={`composer ${composerMode === "note" ? "note-mode" : ""}`}
          >
            <div className="mode-pills" style={{ justifyContent: "space-between", flexWrap: "wrap", alignItems: "center" }}>
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className={`mode-pill ${composerMode === "reply" ? "active-reply" : ""}`}
                  onClick={() => setComposerMode("reply")}
                >
                  Reply
                </button>
                <button
                  type="button"
                  className={`mode-pill ${composerMode === "note" ? "active-note" : ""}`}
                  onClick={() => setComposerMode("note")}
                >
                  Internal note
                </button>
              </div>

              {composerMode === "reply" && !replyLocked && savedReplies.length > 0 && (
                <select
                  className="select"
                  style={{ width: "auto", padding: "5px 8px", fontSize: 12.5 }}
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
                replyLocked
                  ? "This ticket is Closed and cannot receive public replies."
                  : composerMode === "note"
                    ? "Write an internal note (only agents see this)..."
                    : "Write a reply..."
              }
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={replyLocked || sending}
            />

            <button
              type="submit"
              className={`btn btn-full ${composerMode === "note" ? "btn-amber" : "btn-blue"}`}
              disabled={sending || replyLocked || !draft.trim()}
            >
              {sending ? "Sending..." : composerMode === "note" ? "Save note" : "Send"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div>
      {/* Clean top bar */}
      <header className="agent-topbar">
        <div>
          <div className="agent-topbar-title">{workspace?.name || "Helpdesk"}</div>
          <div className="agent-topbar-sub">
            Signed in as {user?.name} ({user?.role})
          </div>
        </div>
        <div className="agent-topbar-actions">
          <button
            type="button"
            className={`btn ${page === "tickets" ? "btn-blue" : "btn-outline"}`}
            style={{ padding: "6px 12px", fontSize: 13 }}
            onClick={() => setPage("tickets")}
          >
            Tickets
          </button>
          <button
            type="button"
            className={`btn ${page === "saved" ? "btn-blue" : "btn-outline"}`}
            style={{ padding: "6px 12px", fontSize: 13 }}
            onClick={() => setPage("saved")}
          >
            Saved replies
          </button>
          <button
            type="button"
            className={`btn ${page === "agents" ? "btn-blue" : "btn-outline"}`}
            style={{ padding: "6px 12px", fontSize: 13 }}
            onClick={() => setPage("agents")}
          >
            Agents
          </button>
          {workspace?.slug && (
            <button
              type="button"
              className="btn btn-outline"
              style={{ padding: "6px 12px", fontSize: 13 }}
              onClick={() => onNavigate(`/support/${workspace.slug}`)}
            >
              Portal ↗
            </button>
          )}
          <button
            type="button"
            className="btn btn-ghost"
            style={{ padding: "6px 10px", fontSize: 13 }}
            onClick={onLogout}
          >
            Log out
          </button>
        </div>
      </header>

      <main className="agent-container">
        {page === "saved" ? (
          <div className="agents-layout">
            <div className="panel">
              <div className="panel-body">
                <h2 className="list-heading" style={{ fontSize: 18 }}>
                  Saved replies ({savedReplies.length})
                </h2>
                {savedReplies.length === 0 ? (
                  <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
                    No saved replies yet. Add a template on the right to insert and edit it inside any ticket reply.
                  </p>
                ) : (
                  savedReplies.map((r) => (
                    <div key={r.id} className="agent-item" style={{ alignItems: "flex-start" }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>{r.title}</div>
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
                        className="btn btn-outline"
                        style={{ padding: "4px 10px", fontSize: 12, flexShrink: 0 }}
                        onClick={() => handleDeleteSavedReply(r.id)}
                      >
                        Delete
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="panel">
              <div className="panel-body">
                <h2 className="list-heading" style={{ fontSize: 18 }}>
                  New saved reply
                </h2>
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
                    <label htmlFor="sr-body">Reply template</label>
                    <textarea
                      id="sr-body"
                      rows={4}
                      className="textarea"
                      placeholder="Please turn off your router for 30 seconds and turn it back on..."
                      value={srBody}
                      onChange={(e) => setSrBody(e.target.value)}
                      required
                    />
                  </div>
                  {srErr && <div className="alert-error">{srErr}</div>}
                  {srMsg && <div className="alert-success">{srMsg}</div>}
                  <button type="submit" className="btn btn-blue btn-full" disabled={savingReply}>
                    {savingReply ? "Saving..." : "Save template"}
                  </button>
                </form>
              </div>
            </div>
          </div>
        ) : page === "agents" ? (
          <div className="agents-layout">
            <div className="panel">
              <div className="panel-body">
                <h2 className="list-heading" style={{ fontSize: 18 }}>
                  Team ({agents.length})
                </h2>
                {agents.map((a) => (
                  <div key={a.id} className="agent-item">
                    <div>
                      <div style={{ fontWeight: 600, fontSize: 14 }}>{a.name}</div>
                      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{a.email}</div>
                    </div>
                    <span className={`badge ${a.role === "owner" ? "badge-open" : "badge-closed"}`}>
                      {a.role}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="panel">
              <div className="panel-body">
                <h2 className="list-heading" style={{ fontSize: 18 }}>
                  Add agent
                </h2>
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
                    <button type="submit" className="btn btn-blue btn-full" disabled={creatingAgent}>
                      {creatingAgent ? "Adding..." : "Add agent"}
                    </button>
                  </form>
                ) : (
                  <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
                    Only the Owner can add agents (server returns <code>403</code> for other roles).
                  </p>
                )}
              </div>
            </div>
          </div>
        ) : (
          /* Screen: Agent Tickets List (PDF p. 7) */
          <div className="panel">
            <div className="panel-body" style={{ paddingBottom: 4 }}>
              <h1 className="list-heading">Tickets</h1>

              <div className="filter-bar">
                {[
                  { key: "mine", label: "My tickets" },
                  { key: "unassigned", label: "Unassigned" },
                  { key: "all", label: "All" },
                ].map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    className={`filter-tab ${view === tab.key ? "active" : ""}`}
                    onClick={() => setView(tab.key)}
                  >
                    {tab.label}
                  </button>
                ))}

                <select
                  className="select"
                  style={{ width: "auto", padding: "7px 10px", fontSize: 13 }}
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

              {error && (
                <div className="alert-error" style={{ marginBottom: 12 }}>
                  {error}
                </div>
              )}
            </div>

            {loading ? (
              <div className="panel-body" style={{ color: "var(--text-muted)", fontSize: 14 }}>
                Loading tickets...
              </div>
            ) : tickets.length === 0 ? (
              <div className="panel-body" style={{ color: "var(--text-muted)", fontSize: 14 }}>
                No tickets found for this view.
              </div>
            ) : (
              <div className="ticket-rows">
                {tickets.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    className="ticket-row"
                    onClick={() => openTicket(t)}
                  >
                    <div className="ticket-row-text">
                      <strong>#{t.number}</strong> {t.subject}{" "}
                      <span className="ticket-row-meta">
                        · {t.customer_name} · {assigneeLabel(t)}
                      </span>
                    </div>
                    <div className="ticket-row-badges">
                      {t.is_overdue && <span className="badge badge-overdue">Overdue</span>}
                      <span className={`badge badge-${t.status}`}>{t.status}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
