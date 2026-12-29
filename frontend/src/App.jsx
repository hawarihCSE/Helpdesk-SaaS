import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import AgentDashboard from "./components/AgentDashboard";
import AuthScreen from "./components/AuthScreen";
import CustomerPortal from "./components/CustomerPortal";

function parsePortalSlug(pathname) {
  const match = pathname.match(/^\/support\/([^/]+)\/?$/);
  return match ? decodeURIComponent(match[1]).toLowerCase() : null;
}

export default function App() {
  const [pathname, setPathname] = useState(() => window.location.pathname);
  const [token, setToken] = useState(() => localStorage.getItem("token") || "");
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [workspace, setWorkspace] = useState(() => {
    try {
      const saved = localStorage.getItem("workspace");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    function handlePopState() {
      setPathname(window.location.pathname);
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  // Re-hydrate user + workspace on refresh (handles expired tokens gracefully)
  useEffect(() => {
    if (!token) return;
    let active = true;
    apiRequest("/auth/me", { token })
      .then((data) => {
        if (!active) return;
        setUser(data.user);
        setWorkspace(data.workspace);
        localStorage.setItem("user", JSON.stringify(data.user));
        if (data.workspace) {
          localStorage.setItem("workspace", JSON.stringify(data.workspace));
        }
      })
      .catch(() => {
        if (active) handleLogout();
      });
    return () => {
      active = false;
    };
  }, [token]);

  function navigate(nextPath) {
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, "", nextPath);
    }
    setPathname(nextPath);
  }

  function handleAuthSuccess(data) {
    localStorage.setItem("token", data.token);
    localStorage.setItem("user", JSON.stringify(data.user));
    if (data.workspace) {
      localStorage.setItem("workspace", JSON.stringify(data.workspace));
    }
    setToken(data.token);
    setUser(data.user);
    setWorkspace(data.workspace || null);

    // Keep customers on their company portal
    if (data.user.role === "customer" && data.workspace?.slug) {
      navigate(`/support/${data.workspace.slug}`);
    }
  }

  function handleLogout() {
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    localStorage.removeItem("workspace");
    setToken("");
    setUser(null);
    setWorkspace(null);
  }

  const portalSlug = parsePortalSlug(pathname);

  if (portalSlug) {
    return (
      <CustomerPortal
        slug={portalSlug}
        token={token}
        user={user}
        workspace={workspace}
        onAuthSuccess={handleAuthSuccess}
        onLogout={handleLogout}
        onNavigate={navigate}
      />
    );
  }

  if (!token || !user) {
    return <AuthScreen onAuthSuccess={handleAuthSuccess} onNavigate={navigate} />;
  }

  // Customers who navigate to "/" get routed to their company portal
  if (user.role === "customer" && workspace?.slug) {
    return (
      <CustomerPortal
        slug={workspace.slug}
        token={token}
        user={user}
        workspace={workspace}
        onAuthSuccess={handleAuthSuccess}
        onLogout={handleLogout}
        onNavigate={navigate}
      />
    );
  }

  return (
    <AgentDashboard
      token={token}
      user={user}
      workspace={workspace}
      onLogout={handleLogout}
      onNavigate={navigate}
    />
  );
}
