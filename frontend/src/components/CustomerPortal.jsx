import { useEffect, useState } from "react";
import { apiRequest, formatDhakaDateTime } from "../api";

const CATEGORIES = ["Connection", "Billing", "Hardware", "Account", "General"];

export default function CustomerPortal({
  slug,
  token,
  user,
  workspace,
  onAuthSuccess,
  onLogout,
  onNavigate,
}) {
  const [portalState, setPortalState] = useState({ slug: null, info: null, error: "" });
  const loadingPortal = portalState.slug !== slug;
  const portalInfo = portalState.slug === slug ? portalState.info : null;
  const portalError = portalState.slug === slug ? portalState.error : "";

  // Customer auth
  const [authMode, setAuthMode] = useState("login"); // login | signup
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authSubmitting, setAuthSubmitting] = useState(false);

  // Screens matching PDF p. 7 & p. 19: list | new | thread
  const [screen, setScreen] = useState("list");
  const [tickets, setTickets] = useState([]);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loadingTickets, setLoadingTickets] = useState(false);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [error, setError] = useState("");

  // DESK-01: New ticket form
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("Connection");
  const [priority, setPriority] = useState("normal");
  const [creating, setCreating] = useState(false);

  // Reply box
  const [replyText, setReplyText] = useState("");
  const [sending, setSending] = useState(false);

  // DESK-10: Rating state
  const [ratingStars, setRatingStars] = useState(0);
  const [ratingComment, setRatingComment] = useState("");
  const [ratingSubmitting, setRatingSubmitting] = useState(false);
  const [ratingError, setRatingError] = useState("");

  const isSignedIntoThisPortal = Boolean(
    token && user && workspace && workspace.slug === slug
  );

  useEffect(() => {
    let active = true;
    apiRequest(`/portal/${encodeURIComponent(slug)}`)
      .then((data) => {
        if (active) setPortalState({ slug, info: data, error: "" });
      })
      .catch((err) => {
        if (active) setPortalState({ slug, info: null, error: err.message });
      });
    return () => {
      active = false;
    };
  }, [slug]);

  async function loadMyTickets() {
    if (!isSignedIntoThisPortal) return;
    setLoadingTickets(true);
    setError("");
    try {
      const data = await apiRequest("/tickets", { token });
      setTickets(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingTickets(false);
    }
  }

  async function openTicketThread(ticket) {
    setSelectedTicket(ticket);
    setRatingStars(0);
    setRatingComment("");
    setRatingError("");
    setScreen("thread");
    setLoadingMsgs(true);
    setError("");
    try {
      // DESK-04: Customer API strictly filters out internal notes on the server
      const data = await apiRequest(`/portal/tickets/${ticket.id}/messages`, { token });
      setMessages(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMsgs(false);
    }
  }

  useEffect(() => {
    if (!isSignedIntoThisPortal) return;
    let active = true;
    apiRequest("/tickets", { token })
      .then((data) => {
        if (!active) return;
        setTickets(data);
        setError("");
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingTickets(false);
      });
    return () => {
      active = false;
    };
  }, [isSignedIntoThisPortal, token]);

  async function handlePortalAuth(e) {
    e.preventDefault();
    setAuthError("");
    setAuthSubmitting(true);
    try {
      if (authMode === "signup") {
        const data = await apiRequest(`/portal/${encodeURIComponent(slug)}/signup`, {
          method: "POST",
          body: { name: authName.trim(), email: authEmail.trim(), password: authPassword },
        });
        onAuthSuccess(data);
      } else {
        const data = await apiRequest("/auth/login", {
          method: "POST",
          body: { email: authEmail.trim(), password: authPassword, workspace_slug: slug },
        });
        onAuthSuccess(data);
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthSubmitting(false);
    }
  }

  async function handleCreateTicket(e) {
    e.preventDefault();
    setCreating(true);
    setError("");
    try {
      const created = await apiRequest("/tickets", {
        method: "POST",
        token,
        body: {
          subject: subject.trim(),
          description: description.trim(),
          category,
          priority,
        },
      });
      setSubject("");
      setDescription("");
      setCategory("Connection");
      setPriority("normal");
      await loadMyTickets();
      await openTicketThread(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  async function handleSendReply(e) {
    e.preventDefault();
    if (!selectedTicket || !replyText.trim()) return;
    setSending(true);
    setError("");
    try {
      const created = await apiRequest(`/portal/tickets/${selectedTicket.id}/messages`, {
        method: "POST",
        token,
        body: { body: replyText.trim() },
      });
      setReplyText("");
      setMessages((prev) => [...prev, created]);
      if (created.ticket_status && created.ticket_status !== selectedTicket.status) {
        setSelectedTicket({ ...selectedTicket, status: created.ticket_status });
      }
      await loadMyTickets();
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  }

  async function handleSubmitRating(e) {
    e.preventDefault();
    if (!selectedTicket || ratingStars < 1) {
      setRatingError("Please select 1 to 5 stars.");
      return;
    }
    setRatingSubmitting(true);
    setRatingError("");
    try {
      const saved = await apiRequest(`/portal/tickets/${selectedTicket.id}/rating`, {
        method: "POST",
        token,
        body: { stars: ratingStars, comment: ratingComment.trim() },
      });
      setSelectedTicket({ ...selectedTicket, rating: saved });
      setRatingStars(0);
      setRatingComment("");
      await loadMyTickets();
    } catch (err) {
      setRatingError(err.message);
    } finally {
      setRatingSubmitting(false);
    }
  }

  if (loadingPortal) {
    return (
      <div className="portal-page">
        <div className="portal-card">
          <div className="portal-body" style={{ textAlign: "center", padding: 32 }}>
            Loading support portal...
          </div>
        </div>
      </div>
    );
  }

  if (portalError || !portalInfo) {
    return (
      <div className="portal-page">
        <div className="portal-card">
          <div className="blue-header">
            <span className="blue-header-title">Portal not found</span>
          </div>
          <div className="portal-body" style={{ textAlign: "center" }}>
            <p style={{ color: "var(--text-muted)", margin: 0 }}>
              No company portal exists at <code>/support/{slug}</code>.
            </p>
            <button
              type="button"
              className="btn btn-blue btn-full"
              onClick={() => onNavigate("/")}
            >
              Go to Login
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Screen: Sign in / Sign up
  if (!isSignedIntoThisPortal) {
    return (
      <div className="portal-page">
        <div className="portal-card">
          <div className="blue-header">
            <span className="blue-header-title">{portalInfo.name}</span>
            <span className="blue-header-meta">Customer</span>
          </div>
          <div className="portal-body">
            <div className="tabs" style={{ marginBottom: 4 }}>
              <button
                type="button"
                className={`tab-btn ${authMode === "login" ? "active" : ""}`}
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                className={`tab-btn ${authMode === "signup" ? "active" : ""}`}
                onClick={() => {
                  setAuthMode("signup");
                  setAuthError("");
                }}
              >
                Sign up
              </button>
            </div>

            <form onSubmit={handlePortalAuth} className="form-stack">
              {authMode === "signup" && (
                <div className="field">
                  <label htmlFor="p-name">Name</label>
                  <input
                    id="p-name"
                    className="input"
                    placeholder="Nusrat Jahan"
                    value={authName}
                    onChange={(e) => setAuthName(e.target.value)}
                    required
                  />
                </div>
              )}
              <div className="field">
                <label htmlFor="p-email">Email</label>
                <input
                  id="p-email"
                  type="email"
                  className="input"
                  placeholder="you@example.com"
                  value={authEmail}
                  onChange={(e) => setAuthEmail(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="p-pass">Password</label>
                <input
                  id="p-pass"
                  type="password"
                  className="input"
                  placeholder={authMode === "signup" ? "At least 6 characters" : "Password"}
                  value={authPassword}
                  onChange={(e) => setAuthPassword(e.target.value)}
                  minLength={authMode === "signup" ? 6 : undefined}
                  required
                />
              </div>
              {authError && <div className="alert-error">{authError}</div>}
              <button type="submit" className="btn btn-blue btn-full" disabled={authSubmitting}>
                {authSubmitting
                  ? "Please wait..."
                  : authMode === "signup"
                    ? "Sign up"
                    : "Sign in"}
              </button>
            </form>
          </div>
        </div>
      </div>
    );
  }

  // Screen: New ticket (PDF p. 7 left phone)
  if (screen === "new") {
    return (
      <div className="portal-page">
        <div className="portal-card">
          <div className="blue-header">
            <div className="blue-header-left">
              <button
                type="button"
                className="header-back-btn"
                onClick={() => setScreen("list")}
              >
                ←
              </button>
              <span className="blue-header-title">New ticket</span>
            </div>
            <span className="blue-header-meta">{portalInfo.name}</span>
          </div>

          <form onSubmit={handleCreateTicket} className="portal-body form-stack">
            <div className="field">
              <label htmlFor="t-subject">Subject</label>
              <input
                id="t-subject"
                className="input"
                placeholder="Internet down since 9 pm"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="t-desc">Description</label>
              <textarea
                id="t-desc"
                rows={4}
                className="textarea"
                placeholder="The router light is red and nothing loads."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="t-cat">Category</label>
              <select
                id="t-cat"
                className="select"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label>Priority</label>
              <div className="priority-group">
                {["low", "normal", "high"].map((p) => (
                  <button
                    key={p}
                    type="button"
                    className={`priority-btn ${priority === p ? "active" : ""}`}
                    onClick={() => setPriority(p)}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            {error && <div className="alert-error">{error}</div>}

            <button type="submit" className="btn btn-blue btn-full" disabled={creating}>
              {creating ? "Opening..." : "Open ticket"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  // Screen: Customer Conversation (PDF p. 19 right phone — replies only!)
  if (screen === "thread" && selectedTicket) {
    return (
      <div className="portal-page">
        <div className="portal-card">
          <div className="blue-header">
            <div className="blue-header-left">
              <button
                type="button"
                className="header-back-btn"
                onClick={() => {
                  setScreen("list");
                  setSelectedTicket(null);
                  setMessages([]);
                }}
              >
                ←
              </button>
              <span className="blue-header-title">Ticket #{selectedTicket.number}</span>
            </div>
            <span className="blue-header-meta">Customer</span>
          </div>

          <div
            style={{
              padding: "12px 18px",
              borderBottom: "1px solid var(--border)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 8,
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 700, fontSize: 15 }}>{selectedTicket.subject}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {selectedTicket.category} · {selectedTicket.priority}
              </div>
            </div>
            <span className={`badge badge-${selectedTicket.status}`}>
              {selectedTicket.status}
            </span>
          </div>

          <div className="convo-messages" style={{ background: "#fff" }}>
            {/* Customer's own opening description on the RIGHT in blue (PDF p. 19) */}
            <div className="bubble-wrap right">
              <div className="bubble-meta">
                You · {formatDhakaDateTime(selectedTicket.created_at)}
              </div>
              <div className="bubble bubble-blue">{selectedTicket.description}</div>
            </div>

            {loadingMsgs ? (
              <div className="convo-meta">Loading replies...</div>
            ) : (
              messages.map((m) => {
                const isMine = m.author_id === user.id;
                return (
                  <div key={m.id} className={`bubble-wrap ${isMine ? "right" : "left"}`}>
                    <div className="bubble-meta">
                      {isMine ? "You" : m.author_name} · {formatDhakaDateTime(m.created_at)}
                    </div>
                    <div className={`bubble ${isMine ? "bubble-blue" : "bubble-grey"}`}>
                      {m.body}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {error && (
            <div style={{ padding: "0 18px 8px" }}>
              <div className="alert-error">{error}</div>
            </div>
          )}

          {/* DESK-10: Rating card after ticket is Resolved / Closed */}
          {(selectedTicket.status === "resolved" || selectedTicket.status === "closed") && (
            <div
              style={{
                padding: "14px 18px",
                borderTop: "1px solid var(--border)",
                background: "#f8fafc",
              }}
            >
              {selectedTicket.rating ? (
                <div style={{ fontSize: 13 }}>
                  <div style={{ fontWeight: 700, marginBottom: 4 }}>
                    Your rating:{" "}
                    <span style={{ color: "#d97706", letterSpacing: 1 }}>
                      {"★".repeat(selectedTicket.rating.stars)}
                      {"☆".repeat(5 - selectedTicket.rating.stars)}
                    </span>{" "}
                    ({selectedTicket.rating.stars}/5)
                  </div>
                  {selectedTicket.rating.comment && (
                    <div style={{ color: "var(--text-secondary)" }}>
                      &ldquo;{selectedTicket.rating.comment}&rdquo;
                    </div>
                  )}
                </div>
              ) : (
                <form onSubmit={handleSubmitRating} className="form-stack" style={{ gap: 8 }}>
                  <div style={{ fontSize: 13, fontWeight: 700 }}>
                    How was our support? Rate this ticket:
                  </div>
                  <div style={{ display: "flex", gap: 6 }}>
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        aria-label={`Rate ${star} star${star > 1 ? "s" : ""}`}
                        onClick={() => setRatingStars(star)}
                        style={{
                          fontSize: 22,
                          lineHeight: 1,
                          padding: "4px 6px",
                          borderRadius: 6,
                          border: "1px solid var(--border-strong)",
                          background: "#fff",
                          color: star <= ratingStars ? "#d97706" : "#9ca3af",
                          cursor: "pointer",
                        }}
                      >
                        ★
                      </button>
                    ))}
                  </div>
                  <input
                    className="input"
                    placeholder="Optional comment..."
                    value={ratingComment}
                    onChange={(e) => setRatingComment(e.target.value)}
                    disabled={ratingSubmitting}
                  />
                  {ratingError && <div className="alert-error">{ratingError}</div>}
                  <button
                    type="submit"
                    className="btn btn-outline-blue"
                    disabled={ratingSubmitting || ratingStars < 1}
                    style={{ alignSelf: "flex-start", padding: "6px 12px", fontSize: 13 }}
                  >
                    {ratingSubmitting ? "Submitting..." : "Submit rating"}
                  </button>
                </form>
              )}
            </div>
          )}

          <form onSubmit={handleSendReply} className="composer">
            {selectedTicket.status === "closed" ? (
              <div style={{ fontSize: 13, color: "var(--text-muted)", textAlign: "center" }}>
                This ticket is Closed and cannot receive new replies.
              </div>
            ) : (
              <>
                <textarea
                  rows={2}
                  className="textarea"
                  placeholder="Write a reply..."
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  disabled={sending}
                />
                {(selectedTicket.status === "pending" ||
                  selectedTicket.status === "resolved") && (
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    Replying will reopen this ticket.
                  </div>
                )}
                <button
                  type="submit"
                  className="btn btn-blue btn-full"
                  disabled={sending || !replyText.trim()}
                >
                  {sending ? "Sending..." : "Send"}
                </button>
              </>
            )}
          </form>
        </div>
      </div>
    );
  }

  // Screen: My tickets (PDF p. 7 middle phone)
  return (
    <div className="portal-page">
      <div className="portal-card">
        <div className="blue-header">
          <span className="blue-header-title">My tickets</span>
          <span className="blue-header-meta">Customer</span>
        </div>

        <div className="portal-body">
          {error && <div className="alert-error">{error}</div>}

          {loadingTickets ? (
            <div style={{ color: "var(--text-muted)", fontSize: 14 }}>Loading tickets...</div>
          ) : tickets.length === 0 ? (
            <div style={{ color: "var(--text-muted)", fontSize: 14, textAlign: "center", padding: "16px 0" }}>
              You haven&apos;t opened any tickets yet.
            </div>
          ) : (
            <div>
              {tickets.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className="portal-ticket-row"
                  onClick={() => openTicketThread(t)}
                >
                  <span className="portal-ticket-title">
                    <strong>#{t.number}</strong> {t.subject}
                  </span>
                  <span className={`badge badge-${t.status}`}>{t.status}</span>
                </button>
              ))}
            </div>
          )}

          <button
            type="button"
            className="btn btn-outline-blue btn-full"
            onClick={() => setScreen("new")}
          >
            + New ticket
          </button>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              paddingTop: 10,
              borderTop: "1px solid var(--border)",
              fontSize: 12.5,
              color: "var(--text-muted)",
            }}
          >
            <span>
              {user.name} · {portalInfo.name}
            </span>
            <div style={{ display: "flex", gap: 6 }}>
              {user.role !== "customer" && (
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ padding: "4px 8px", fontSize: 12 }}
                  onClick={() => onNavigate("/")}
                >
                  Agent view
                </button>
              )}
              <button
                type="button"
                className="btn btn-ghost"
                style={{ padding: "4px 8px", fontSize: 12 }}
                onClick={onLogout}
              >
                Log out
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
