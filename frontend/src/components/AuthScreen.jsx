import { useState } from "react";
import { apiRequest } from "../api";

function slugify(value) {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 50);
}

export default function AuthScreen({ onAuthSuccess, onNavigate }) {
  const [mode, setMode] = useState("login"); // login | signup
  const [companyName, setCompanyName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  function handleCompanyChange(value) {
    setCompanyName(value);
    if (!slugEdited) {
      setSlug(slugify(value));
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (mode === "login") {
        const data = await apiRequest("/auth/login", {
          method: "POST",
          body: { email, password },
        });
        onAuthSuccess(data);
      } else {
        const data = await apiRequest("/auth/signup", {
          method: "POST",
          body: { company_name: companyName, slug, name, email, password },
        });
        onAuthSuccess(data);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="blue-header">
          <span className="blue-header-title">Team Delta Helpdesk</span>
          <span className="blue-header-meta">Agent</span>
        </div>

        <div className="auth-body">
          <div className="tabs" role="tablist">
            <button
              type="button"
              className={`tab-btn ${mode === "login" ? "active" : ""}`}
              onClick={() => {
                setMode("login");
                setError("");
              }}
            >
              Log in
            </button>
            <button
              type="button"
              className={`tab-btn ${mode === "signup" ? "active" : ""}`}
              onClick={() => {
                setMode("signup");
                setError("");
              }}
            >
              Sign up company
            </button>
          </div>

          <form onSubmit={handleSubmit} className="form-stack">
            {mode === "signup" && (
              <>
                <div className="field">
                  <label htmlFor="company">Company name</label>
                  <input
                    id="company"
                    className="input"
                    placeholder="DhakaNet Support"
                    value={companyName}
                    onChange={(e) => handleCompanyChange(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="slug">Portal slug</label>
                  <input
                    id="slug"
                    className="input"
                    placeholder="dhakanet"
                    value={slug}
                    onChange={(e) => {
                      setSlugEdited(true);
                      setSlug(slugify(e.target.value));
                    }}
                    required
                  />
                  <div className="field-hint">
                    Customer portal: <code>/support/{slug || "company"}</code>
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="owner-name">Your name (Owner)</label>
                  <input
                    id="owner-name"
                    className="input"
                    placeholder="Hawarih"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                </div>
              </>
            )}

            <div className="field">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                className="input"
                placeholder="name@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                className="input"
                placeholder={mode === "signup" ? "At least 6 characters" : "Password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={mode === "signup" ? 6 : undefined}
              />
            </div>

            {error && <div className="alert-error">{error}</div>}

            <button type="submit" className="btn btn-blue btn-full" disabled={submitting}>
              {submitting
                ? "Please wait..."
                : mode === "login"
                  ? "Log in"
                  : "Create workspace"}
            </button>
          </form>

          <div
            style={{
              marginTop: 18,
              paddingTop: 14,
              borderTop: "1px solid var(--border)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              fontSize: 13,
              color: "var(--text-muted)",
              gap: 8,
              flexWrap: "wrap",
            }}
          >
            <span>Customer?</span>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ color: "var(--blue)", padding: "4px 8px" }}
              onClick={() => onNavigate("/support/dhakanet")}
            >
              Open /support/dhakanet →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
