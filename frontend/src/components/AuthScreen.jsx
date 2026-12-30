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

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="16" fill="#fff" />
      <path
        d="M16 6.5c4.2 4 5.8 8.2 5.8 12.6L16 16l-5.8 3.1c0-4.4 1.6-8.6 5.8-12.6z"
        fill="#1B48E8"
      />
      <path d="M16 18.5l4.6 6.5h-9.2z" fill="#1B48E8" />
    </svg>
  );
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
    <div className="fm-hero">
      <nav className="fm-nav" aria-label="Main">
        <span className="fm-brand">
          <BrandMark />
          Team Delta
        </span>
        <button
          type="button"
          className="btn btn-white"
          style={{ borderRadius: 99, height: 36 }}
          onClick={() => onNavigate("/support/dhakanet")}
        >
          Customer Portal →
        </button>
      </nav>

      <main className="fm-auth-body">
        <div>
          <span className="fm-hero-badge">
            <i>
              <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.4">
                <path d="m12 4 9 4.5-9 4.5-9-4.5z" fill="currentColor" />
                <path d="m3 13 9 4.5 9-4.5" />
              </svg>
            </i>
            Multi-tenant helpdesk · Project I2
          </span>
          <h1 className="fm-hero-title">
            Support that adapts to every team
          </h1>
          <p className="fm-hero-sub">
            One calm workspace for customer portals, internal notes, overdue alerts, and clean ticket resolution across every company.
          </p>
        </div>

        <section className="fm-float-card" aria-label="Sign in or create company workspace">
          <div className="fm-tabs" role="tablist">
            <button
              type="button"
              className={`fm-tab ${mode === "login" ? "active" : ""}`}
              onClick={() => {
                setMode("login");
                setError("");
              }}
            >
              Log in
            </button>
            <button
              type="button"
              className={`fm-tab ${mode === "signup" ? "active" : ""}`}
              onClick={() => {
                setMode("signup");
                setError("");
              }}
            >
              Create company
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
                    Customers visit <code>/support/{slug || "company"}</code>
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

            <button
              type="submit"
              className="btn btn-ink btn-full"
              style={{ height: 40, borderRadius: 6 }}
              disabled={submitting}
            >
              {submitting
                ? "Please wait..."
                : mode === "login"
                  ? "Sign in to workspace"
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
              fontSize: 12.5,
              color: "var(--text-muted)",
              gap: 8,
            }}
          >
            <span>Opening a support ticket?</span>
            <button
              type="button"
              style={{ color: "var(--blue)", fontWeight: 500, fontSize: 12.5 }}
              onClick={() => onNavigate("/support/dhakanet")}
            >
              /support/dhakanet →
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
