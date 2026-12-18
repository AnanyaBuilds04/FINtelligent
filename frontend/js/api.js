// Centralised API client with CSRF handling, error normalization, and 401 session redirect.

const API_BASE = "/api/v1";
let cachedCsrfToken = null;

export function setCsrfToken(token) {
  if (token) cachedCsrfToken = token;
}

export async function ensureCsrfToken() {
  if (cachedCsrfToken) return cachedCsrfToken;
  const res = await fetch(`${API_BASE}/auth/csrf`, { credentials: "same-origin" });
  const json = await res.json();
  if (json?.success && json.data?.csrf_token) {
    cachedCsrfToken = json.data.csrf_token;
  }
  return cachedCsrfToken;
}

export async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = {
    Accept: "application/json",
    ...(options.headers || {}),
  };

  let body = options.body;
  if (body && typeof body === "object" && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const token = await ensureCsrfToken();
    if (token) headers["X-CSRF-Token"] = token;
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body,
      credentials: "same-origin",
    });
  } catch (networkErr) {
    const err = new Error("Network error. Please check your connection and try again.");
    err.code = "NETWORK_ERROR";
    err.fields = {};
    throw err;
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (response.status === 401 && !options.skipAuthRedirect) {
    window.location.href = "/login?expired=1";
    const err = new Error("Session expired. Please log in again.");
    err.code = "UNAUTHORIZED";
    err.status = 401;
    throw err;
  }

  if (!response.ok || !payload?.success) {
    const message = payload?.error?.message || `Request failed (${response.status})`;
    const err = new Error(message);
    err.status = response.status;
    err.code = payload?.error?.code || "API_ERROR";
    err.fields = payload?.error?.fields || {};
    throw err;
  }

  return payload;
}

export const api = {
  get: (path, opts) => apiRequest(path, { ...opts, method: "GET" }),
  post: (path, body, opts) => apiRequest(path, { ...opts, method: "POST", body }),
  put: (path, body, opts) => apiRequest(path, { ...opts, method: "PUT", body }),
  delete: (path, body, opts) => apiRequest(path, { ...opts, method: "DELETE", body }),
};
