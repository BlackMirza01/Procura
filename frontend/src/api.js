const TOKEN_KEY = "procura_token";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.json) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, {
    ...options,
    headers,
    body: options.json ? JSON.stringify(options.json) : options.body,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

export function login(email, password) {
  const body = new URLSearchParams();
  body.set("username", email);
  body.set("password", password);
  return request("/api/auth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
}

export const api = {
  me: () => request("/api/auth/me"),
  cases: () => request("/api/cases"),
  case: (id) => request(`/api/cases/${id}`),
  createCase: (payload) => request("/api/cases", { method: "POST", json: payload }),
  upload: async (id, file) => {
    const fd = new FormData();
    fd.append("file", file);
    return request(`/api/cases/${id}/files`, { method: "POST", body: fd });
  },
  run: (id) => request(`/api/cases/${id}/run`, { method: "POST" }),
  events: (id) => request(`/api/cases/${id}/events`),
  approvals: (id) => request(`/api/cases/${id}/approvals`),
  openApprovals: () => request("/api/approvals?status=open"),
  decide: (approvalId, payload) =>
    request(`/api/approvals/${approvalId}`, { method: "POST", json: payload }),
};
