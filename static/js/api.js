/**
 * Shared API utility — handles JWT token injection and 401 refresh.
 */
const API = {
  async request(url, options = {}) {
    const token = localStorage.getItem("access_token");
    options.headers = options.headers || {};
    if (token) options.headers["Authorization"] = `Bearer ${token}`;
    if (!options.headers["Content-Type"] && !(options.body instanceof FormData)) {
      options.headers["Content-Type"] = "application/json";
    }

    let res = await fetch(url, options);

    // Try token refresh on 401
    if (res.status === 401) {
      const refreshed = await API.refresh();
      if (refreshed) {
        options.headers["Authorization"] = `Bearer ${localStorage.getItem("access_token")}`;
        res = await fetch(url, options);
      } else {
        API.redirectLogin();
        return null;
      }
    }
    return res;
  },

  async refresh() {
    const refreshToken = localStorage.getItem("refresh_token");
    if (!refreshToken) return false;
    try {
      const res = await fetch("/api/refresh", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${refreshToken}`,
        },
      });
      if (!res.ok) return false;
      const data = await res.json();
      localStorage.setItem("access_token", data.access_token);
      return true;
    } catch {
      return false;
    }
  },

  redirectLogin() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    window.location.href = "/login";
  },

  getUser() {
    try { return JSON.parse(localStorage.getItem("user") || "null"); } catch { return null; }
  },

  requireAuth() {
    const token = localStorage.getItem("access_token");
    if (!token) { this.redirectLogin(); return false; }
    return true;
  },
};

// Logout handler attached globally
document.addEventListener("DOMContentLoaded", () => {
  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async (e) => {
      e.preventDefault();
      await API.request("/api/logout", { method: "POST" });
      API.redirectLogin();
    });
  }
});
