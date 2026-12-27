import { useEffect, useState } from "react";
import { apiRequest } from "./api";

// DESK-02: PDF অনুযায়ী Allowed status transitions
const ALLOWED_NEXT_STATUSES = {
  open: ["pending", "resolved"],
  pending: ["open", "resolved"],
  resolved: ["open", "closed"],
  closed: [],
};

const STATUS_COLORS = {
  open: { bg: "#dbeafe", text: "#1d4ed8" },
  pending: { bg: "#fef3c7", text: "#b45309" },
  resolved: { bg: "#dcfce7", text: "#15803d" },
  closed: { bg: "#e5e7eb", text: "#374151" },
};

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("token") || "");
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem("user");
    return saved ? JSON.parse(saved) : null;
  });

  // Login form state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");

  // DESK-06: Agent lists state
  const [view, setView] = useState("mine"); // mine | unassigned | all
  const [statusFilter, setStatusFilter] = useState(""); // "" | open | pending | resolved | closed
  const [tickets, setTickets] = useState([]);
  const [agents, setAgents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(e) {
    e.preventDefault();
    setAuthError("");
    try {
      const data = await apiRequest("/auth/login", {
        method: "POST",
        body: { email, password },
      });
      localStorage.setItem("token", data.token);
      localStorage.setItem("user", JSON.stringify(data.user));
      setToken(data.token);
      setUser(data.user);
    } catch (err) {
      setAuthError(err.message);
    }
  }

  function handleLogout() {
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    setToken("");
    setUser(null);
    setTickets([]);
  }

  async function loadTickets() {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (user?.role !== "customer") params.set("view", view);
      if (statusFilter) params.set("status", statusFilter);
      const data = await apiRequest(`/tickets?${params.toString()}`, { token });
      setTickets(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadAgents() {
    if (!token || user?.role === "customer") return;
    try {
      const data = await apiRequest("/agents", { token });
      setAgents(data);
    } catch {
      // ignore if not agent/owner
    }
  }

  useEffect(() => {
    loadAgents();
  }, [token]);

  useEffect(() => {
    loadTickets();
  }, [token, view, statusFilter]);

  async function handleAssign(ticketId, assigneeId) {
    if (!assigneeId) return;
    setError("");
    try {
      await apiRequest(`/tickets/${ticketId}/assign`, {
        method: "PATCH",
        token,
        body: { assignee_id: assigneeId },
      });
      await loadTickets();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleStatusChange(ticketId, newStatus) {
    setError("");
    try {
      await apiRequest(`/tickets/${ticketId}/status`, {
        method: "PATCH",
        token,
        body: { status: newStatus },
      });
      await loadTickets();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!token) {
    return (
      <div style={{ maxWidth: 380, margin: "80px auto", fontFamily: "sans-serif" }}>
        <h2>Team Delta Helpdesk — Agent Login</h2>
        <form onSubmit={handleLogin} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <input
            type="email"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            style={{ padding: 10 }}
          />
          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            style={{ padding: 10 }}
          />
          {authError && <div style={{ color: "crimson", fontSize: 14 }}>{authError}</div>}
          <button type="submit" style={{ padding: 10, background: "#2563eb", color: "#fff", border: 0, cursor: "pointer" }}>
            Log in
          </button>
        </form>
      </div>
    );
  }

  return (
    <div style={{ maxWidth: 900, margin: "32px auto", padding: "0 16px", fontFamily: "sans-serif" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 }}>
        <div>
          <h2 style={{ margin: 0 }}>Tickets</h2>
          <small style={{ color: "#555" }}>
            Signed in as {user?.name} ({user?.role})
          </small>
        </div>
        <button onClick={handleLogout} style={{ padding: "6px 12px", cursor: "pointer" }}>
          Log out
        </button>
      </div>

      {/* DESK-06: My tickets | Unassigned | All + Status filter */}
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginBottom: 20 }}>
        {[
          { key: "mine", label: "My tickets" },
          { key: "unassigned", label: "Unassigned" },
          { key: "all", label: "All" },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setView(tab.key)}
            style={{
              padding: "8px 14px",
              borderRadius: 6,
              border: "1px solid #d1d5db",
              background: view === tab.key ? "#2563eb" : "#f3f4f6",
              color: view === tab.key ? "#fff" : "#111",
              cursor: "pointer",
            }}
          >
            {tab.label}
          </button>
        ))}

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          style={{ padding: "8px 12px", borderRadius: 6, border: "1px solid #d1d5db" }}
        >
          <option value="">Status: any</option>
          <option value="open">Open</option>
          <option value="pending">Pending</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      {error && (
        <div style={{ padding: 10, background: "#fee2e2", color: "#991b1b", borderRadius: 6, marginBottom: 16 }}>
          {error}
        </div>
      )}

      {loading ? (
        <p>Loading tickets...</p>
      ) : tickets.length === 0 ? (
        <p style={{ color: "#666" }}>No tickets found for this filter.</p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {tickets.map((t) => {
            const badge = STATUS_COLORS[t.status] || STATUS_COLORS.open;
            const nextStatuses = ALLOWED_NEXT_STATUSES[t.status] || [];
            return (
              <div
                key={t.id}
                style={{
                  border: "1px solid #e5e7eb",
                  borderRadius: 8,
                  padding: 14,
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 12,
                }}
              >
                <div>
                  <div style={{ fontWeight: 600 }}>
                    #{t.number} {t.subject}
                  </div>
                  <div style={{ fontSize: 13, color: "#6b7280", marginTop: 4 }}>
                    Category: {t.category} · Priority: {t.priority}
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  {/* DESK-03: Assign dropdown */}
                  <select
                    value={t.assignee_id || ""}
                    onChange={(e) => handleAssign(t.id, e.target.value)}
                    style={{ padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db" }}
                  >
                    <option value="">Unassigned</option>
                    {agents.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} ({a.role})
                      </option>
                    ))}
                  </select>

                  {/* Current status badge */}
                  <span
                    style={{
                      padding: "4px 10px",
                      borderRadius: 999,
                      fontSize: 13,
                      fontWeight: 600,
                      background: badge.bg,
                      color: badge.text,
                      textTransform: "capitalize",
                    }}
                  >
                    {t.status}
                  </span>

                  {/* DESK-02: Allowed status transition buttons */}
                  {nextStatuses.map((st) => (
                    <button
                      key={st}
                      onClick={() => handleStatusChange(t.id, st)}
                      style={{
                        padding: "5px 10px",
                        fontSize: 12,
                        borderRadius: 6,
                        border: "1px solid #9ca3af",
                        background: "#fff",
                        cursor: "pointer",
                        textTransform: "capitalize",
                      }}
                    >
                      Mark {st}
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}