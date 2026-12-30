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

  // Screens: list | new | thread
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

  function renderHeader(title, meta, backHandler) {
    return (
      <header className="fm-portal-top">
        <div className="fm-portal-top-left">
          {backHandler && (
            <button type="button" className="fm-portal-back" onClick={backHandler}>
              ←
            </button>
          )}
          <svg viewBox="0 0 32 32" width="24" height="24" aria-hidden="true">
            <circle cx="16" cy="16" r="16" fill="#fff" />
            <path
              d="M16 7c3.8 3.6 5.2 7.4 5.2 11.4L16 15.6l-5.2 2.8c0-4 1.4-7.8 5.2-11.4z"
              fill="#1B48E8"
            />
          </svg>
          <span className="fm-portal-brand-title">{title}</span>
        </div>
        <span style={{ fontSize: 12, opacity: 0.9, whiteSpace: "nowrap" }}>{meta}</span>
      </header>
    );
  }

  if (loadingPortal) {
    return (
      <div className="fm-portal-page dot-canvas">
        {renderHeader("Support", "Loading…")}
        <main className="fm-portal-body">
          <div className="fm-card fm-card-pad" style={{ textAlign: "center", color: "var(--text-muted)" }}>
            Loading support portal…
          </div>
        </main>
      </div>
    );
  }

  if (portalError || !portalInfo) {
    return (
      <div className="fm-portal-page dot-canvas">
        {renderHeader("Portal not found", "404")}
        <main className="fm-portal-body">
          <div className="fm-card fm-card-pad" style={{ textAlign: "center" }}>
            <h2 style={{ fontSize: 28, marginBottom: 8 }}>Portal not found</h2>
            <p style={{ color: "var(--text-muted)", marginBottom: 18 }}>
              No company portal exists at <code>/support/{slug}</code>.
            </p>
            <button
              type="button"
              className="btn btn-ink btn-full"
              onClick={() => onNavigate("/")}
            >
              Go to workspace login
            </button>
          </div>
        </main>
      </div>
    );
  }

  if (!isSignedIntoThisPortal) {
    return (
      <div className="fm-portal-page dot-canvas">
        {renderHeader(portalInfo.name, "Customer Portal")}
        <main className="fm-portal-body" style={{ maxWidth: 440 }}>
          <div style={{ textAlign: "center", marginBottom: 20 }}>
            <h1 style={{ fontSize: 34, lineHeight: 1.05, marginBottom: 6 }}>
              {portalInfo.name}
            </h1>
            <p style={{ fontSize: 13.5, color: "var(--text-muted)" }}>
              Sign in or create an account to open and track your requests.
            </p>
          </div>

          <div className="fm-card fm-card-pad">
            <div className="fm-tabs">
              <button
                type="button"
                className={`fm-tab ${authMode === "login" ? "active" : ""}`}
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                className={`fm-tab ${authMode === "signup" ? "active" : ""}`}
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
                  <label htmlFor="p-name">Full name</label>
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
              <button type="submit" className="btn btn-ink btn-full" disabled={authSubmitting}>
                {authSubmitting
                  ? "Please wait…"
                  : authMode === "signup"
                    ? "Create account"
                    : "Sign in"}
              </button>
            </form>
          </div>
        </main>
      </div>
    );
  }

  if (screen === "new") {
    return (
      <div className="fm-portal-page dot-canvas">
        {renderHeader("New ticket", portalInfo.name, () => setScreen("list"))}
        <main className="fm-portal-body">
          <h1 style={{ fontSize: 32, marginBottom: 14 }}>Open a request</h1>
          <form onSubmit={handleCreateTicket} className="fm-card fm-card-pad form-stack">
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
              <div className="fm-priority-seg">
                {["low", "normal", "high"].map((p) => (
                  <button
                    key={p}
                    type="button"
                    className={`fm-priority-btn ${priority === p ? "active" : ""}`}
                    onClick={() => setPriority(p)}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            {error && <div className="alert-error">{error}</div>}

            <button type="submit" className="btn btn-ink btn-full" disabled={creating}>
              {creating ? "Opening…" : "Open ticket"}
            </button>
          </form>
        </main>
      </div>
    );
  }

  if (screen === "thread" && selectedTicket) {
    return (
      <div className="fm-portal-page dot-canvas">
        {renderHeader(`Ticket #${selectedTicket.number}`, "Customer", () => {
          setScreen("list");
          setSelectedTicket(null);
          setMessages([]);
        })}

        <main className="fm-portal-body">
          <div className="fm-card fm-card-pad" style={{ marginBottom: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <em className="draft-tag">#{selectedTicket.number}</em>
              <span className={`badge badge-${selectedTicket.status}`}>
                {selectedTicket.status}
              </span>
            </div>
            <h2 style={{ fontSize: 24, lineHeight: 1.15, marginBottom: 4 }}>
              {selectedTicket.subject}
            </h2>
            <div style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
              {selectedTicket.category} · {selectedTicket.priority} priority
            </div>
          </div>

          <div className="fm-thread" style={{ marginBottom: 14 }}>
            <div className="fm-node right">
              <div className="fm-node-head">
                You
                <span>{formatDhakaDateTime(selectedTicket.created_at)}</span>
              </div>
              <div className="fm-node-body">{selectedTicket.description}</div>
            </div>

            {loadingMsgs ? (
              <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Loading replies…</div>
            ) : (
              messages.map((m) => {
                const isMine = m.author_id === user.id;
                return (
                  <div key={m.id} className={`fm-node ${isMine ? "right" : "left"}`}>
                    <div className="fm-node-head">
                      {isMine ? "You" : m.author_name}
                      <span>{formatDhakaDateTime(m.created_at)}</span>
                    </div>
                    <div className="fm-node-body">{m.body}</div>
                  </div>
                );
              })
            )}
          </div>

          {error && (
            <div className="alert-error" style={{ marginBottom: 12 }}>
              {error}
            </div>
          )}

          {/* DESK-10: Rating card after ticket is Resolved / Closed */}
          {(selectedTicket.status === "resolved" || selectedTicket.status === "closed") && (
            <div className="fm-card fm-card-pad" style={{ marginBottom: 14 }}>
              {selectedTicket.rating ? (
                <div style={{ fontSize: 13.5 }}>
                  <div style={{ fontWeight: 500, marginBottom: 4 }}>
                    Your rating:{" "}
                    <span style={{ color: "var(--orange)", letterSpacing: 1 }}>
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
                <form onSubmit={handleSubmitRating} className="form-stack" style={{ gap: 10 }}>
                  <div style={{ fontSize: 13, fontWeight: 500 }}>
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
                          padding: "5px 8px",
                          borderRadius: 6,
                          border: "1px solid var(--border-strong)",
                          background: "#fff",
                          color: star <= ratingStars ? "#f08a24" : "#d4d4d8",
                        }}
                      >
                        ★
                      </button>
                    ))}
                  </div>
                  <input
                    className="input"
                    placeholder="Optional comment…"
                    value={ratingComment}
                    onChange={(e) => setRatingComment(e.target.value)}
                    disabled={ratingSubmitting}
                  />
                  {ratingError && <div className="alert-error">{ratingError}</div>}
                  <button
                    type="submit"
                    className="pillb k"
                    style={{ alignSelf: "flex-start", height: 32, padding: "0 14px" }}
                    disabled={ratingSubmitting || ratingStars < 1}
                  >
                    {ratingSubmitting ? "Submitting…" : "Submit rating"}
                  </button>
                </form>
              )}
            </div>
          )}

          <form onSubmit={handleSendReply} className="fm-composer">
            {selectedTicket.status === "closed" ? (
              <div style={{ fontSize: 13, color: "var(--text-muted)", textAlign: "center" }}>
                This ticket is Closed and cannot receive new replies.
              </div>
            ) : (
              <>
                <textarea
                  rows={2}
                  className="textarea"
                  placeholder="Write a reply…"
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  disabled={sending}
                />
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                    {selectedTicket.status === "pending" || selectedTicket.status === "resolved"
                      ? "Replying will reopen this ticket."
                      : "Times shown in Asia/Dhaka"}
                  </span>
                  <button
                    type="submit"
                    className="pillb k"
                    style={{ height: 32, padding: "0 16px" }}
                    disabled={sending || !replyText.trim()}
                  >
                    {sending ? "Sending…" : "Send"}
                  </button>
                </div>
              </>
            )}
          </form>
        </main>
      </div>
    );
  }

  return (
    <div className="fm-portal-page dot-canvas">
      {renderHeader("My tickets", portalInfo.name)}

      <main className="fm-portal-body">
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "space-between",
            gap: 12,
            marginBottom: 16,
            flexWrap: "wrap",
          }}
        >
          <div>
            <h1 style={{ fontSize: 34, lineHeight: 1.05 }}>My tickets</h1>
            <p style={{ fontSize: 12.5, color: "var(--text-muted)", marginTop: 4 }}>
              Signed in as {user.name}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-ink"
            style={{ borderRadius: 99, height: 36 }}
            onClick={() => setScreen("new")}
          >
            + New ticket
          </button>
        </div>

        {error && (
          <div className="alert-error" style={{ marginBottom: 12 }}>
            {error}
          </div>
        )}

        <div className="fm-card">
          {loadingTickets ? (
            <div className="fm-card-pad" style={{ color: "var(--text-muted)", fontSize: 13 }}>
              Loading tickets…
            </div>
          ) : tickets.length === 0 ? (
            <div className="fm-card-pad" style={{ textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>
              You haven&apos;t opened any tickets yet.
            </div>
          ) : (
            <div className="fm-ticket-list">
              {tickets.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className="fm-ticket-row"
                  onClick={() => openTicketThread(t)}
                >
                  <div style={{ minWidth: 0 }}>
                    <div className="fm-ticket-title-row">
                      <span className="fm-ticket-num">#{t.number}</span>
                      <span className="fm-ticket-subject">{t.subject}</span>
                    </div>
                    <div className="fm-ticket-meta">
                      {t.category} · {t.priority} · {formatDhakaDateTime(t.created_at)}
                    </div>
                  </div>
                  <span className={`badge badge-${t.status}`}>{t.status}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: 18,
            fontSize: 12.5,
            color: "var(--text-muted)",
          }}
        >
          <span>{portalInfo.name}</span>
          <div style={{ display: "flex", gap: 6 }}>
            {user.role !== "customer" && (
              <button
                type="button"
                className="pillb"
                onClick={() => onNavigate("/")}
              >
                Agent view
              </button>
            )}
            <button type="button" className="pillb" onClick={onLogout}>
              Log out
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}
