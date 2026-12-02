// Same-origin API client. All service calls go through the frontend gateway: /api/<service>/<path>.

const SESSION_KEY = "securedrive.session";

export const session = {
  get() {
    try { return JSON.parse(sessionStorage.getItem(SESSION_KEY)); } catch { return null; }
  },
  set(value) { sessionStorage.setItem(SESSION_KEY, JSON.stringify(value)); },
  clear() { sessionStorage.removeItem(SESSION_KEY); },
  isStaff() { const s = this.get(); return !!s && (s.role === "ADJUSTER" || s.role === "ADMIN"); },
};

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details || {};
  }
}

export async function api(service, path, { method = "GET", json, form, raw = false, query } = {}) {
  const headers = {};
  const current = session.get();
  if (current) headers.Authorization = `Bearer ${current.token}`;
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // the browser sets the multipart boundary
  }
  const qs = query ? `?${new URLSearchParams(Object.entries(query).filter(([, v]) => v !== "" && v != null))}` : "";
  let response;
  try {
    response = await fetch(`/api/${service}${path}${qs}`, { method, headers, body });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Cannot reach the server. Is the platform running?");
  }
  if (response.status === 401 && current) {
    session.clear();
    window.location.hash = "#/login";
  }
  if (!response.ok) {
    let data = {};
    try { data = await response.json(); } catch { /* non-JSON error */ }
    const error = data.error || {};
    throw new ApiError(response.status, error.code || `HTTP_${response.status}`, error.message || response.statusText,
      error.details);
  }
  if (raw) return response;
  return response.status === 204 ? null : response.json();
}

export async function signIn(email, password) {
  const token = await api("customer", "/auth/login", { method: "POST", json: { email, password } });
  session.set({ token: token.access_token, role: token.role });
  const me = await api("customer", "/customers/me");
  session.set({ token: token.access_token, role: token.role, id: me.id, email: me.email, name: me.full_name });
  return session.get();
}
