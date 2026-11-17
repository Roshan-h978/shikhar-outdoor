import { API_BASE } from "../lib/config";

const ACCESS = "so_access";
const REFRESH = "so_refresh";

export const tokens = {
  get access() { try { return localStorage.getItem(ACCESS); } catch { return null; } },
  get refresh() { try { return localStorage.getItem(REFRESH); } catch { return null; } },
  set(access, refresh) {
    try {
      if (access) localStorage.setItem(ACCESS, access);
      if (refresh) localStorage.setItem(REFRESH, refresh);
    } catch { /* storage blocked */ }
  },
  clear() { try { localStorage.removeItem(ACCESS); localStorage.removeItem(REFRESH); } catch { /* noop */ } },
};

const SERVER_ERROR = "The server had a problem. Try again in a minute.";
const TIMEOUT = 20000;
const UPLOAD_TIMEOUT = 120000;
const LOCK_WAIT = 30000; // longer than one refresh, so a healthy tab always finishes first

export class ApiError extends Error {
  constructor(message, status, data) { super(message); this.status = status; this.data = data; this.code = data?.code; }
}

// Turn DRF error payloads into one readable sentence. 5xx bodies are never shown:
// they can hold stack traces or a proxy's HTML page.
function readError(data, status) {
  if (status >= 500) return SERVER_ERROR;
  if (!data) return "Request failed.";
  if (typeof data === "string") return /^\s*</.test(data) ? "Request failed." : data.slice(0, 200);
  if (Array.isArray(data)) return data.length ? readError(data[0], status) : "Request failed.";
  if (typeof data !== "object") return String(data);
  if (data.detail) return readError(data.detail, status);
  if (data.error) return readError(data.error, status);
  const first = Object.entries(data)[0];
  if (first) {
    const [field, val] = first;
    const msg = readError(val, status);
    return field === "non_field_errors" ? msg : `${field.replace(/_/g, " ")}: ${msg}`;
  }
  return "Request failed.";
}

// Retry-After isn't readable cross-origin unless the API exposes it, so DRF's sentence is the fallback.
function rateLimited(res, data) {
  const secs = Number(res.headers.get("Retry-After")) || Number(/(\d+) seconds?/.exec(data?.detail || "")?.[1]);
  const wait = !secs ? "a minute" : secs < 90 ? `${secs} seconds` : `${Math.ceil(secs / 60)} minutes`;
  return `Too many requests right now. Try again in ${wait}.`;
}

const timeoutSignal = (ms) => (typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(ms) : undefined);

const unreachable = (cause) => new ApiError(
  cause?.name === "TimeoutError"
    ? "The shop server took too long to answer. Try again."
    : "Can't reach the shop server. Check your connection and try again.",
  0
);

// Blacklists a refresh token. keepalive lets it finish if the page is closing.
export function revokeRefresh(refresh) {
  return fetch(API_BASE + "logout/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
    keepalive: true,
    signal: timeoutSignal(TIMEOUT),
  }).catch(() => { /* the local sign-out already happened */ });
}

// "ok": storage holds a usable pair, or the user signed out meanwhile (recover checks).
// "rejected": the server refused the refresh token. "down": no verdict, so keep the session.
async function postRefresh(failed) {
  const sent = tokens.refresh;
  if (!sent) return "rejected";
  if (tokens.access !== failed) return "ok"; // another tab rotated while this one waited for the lock
  try {
    const r = await fetch(API_BASE + "token/refresh/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: sent }),
      signal: timeoutSignal(TIMEOUT),
    });
    if (r.status === 400 || r.status === 401) return "rejected";
    if (!r.ok) return "down";
    const d = await r.json();
    if (!d?.access) return "down";
    // Storage changed during the call: a logout or new login wins over this response.
    // Rotation just minted a live token nobody will use, so it must die on the server too.
    if (tokens.refresh === sent) tokens.set(d.access, d.refresh);
    else if (d.refresh) revokeRefresh(d.refresh);
    return "ok";
  } catch {
    return "down";
  }
}

// Refresh tokens are single use here (rotation + blacklist), so tabs must take turns.
async function withRefreshLock(fn) {
  if (!navigator.locks?.request) return fn();
  return navigator.locks.request("so_refresh", { signal: timeoutSignal(LOCK_WAIT) }, fn);
}

let refreshing = null;
function refreshAccess(failed) {
  refreshing ||= withRefreshLock(() => postRefresh(failed))
    .catch(() => "down")
    .finally(() => { refreshing = null; });
  return refreshing;
}

// After `failed` earned a 401: "retry" with the stored token, carry on as "anon",
// or "down" when the session can't be judged right now.
async function recover(failed) {
  if (!tokens.access) return "anon"; // signed out while the request was in flight
  if (tokens.access !== failed) return "retry"; // already rotated by another request or tab
  const result = await refreshAccess(failed);
  if (result === "ok") return tokens.access ? "retry" : "anon";
  if (tokens.access && tokens.access !== failed) return "retry"; // another tab won the rotation
  if (result === "down") return "down";
  tokens.clear();
  window.dispatchEvent(new Event("auth:expired"));
  return "anon";
}

export async function http(path, { method = "GET", body, form, retry = true, auth = true, timeout } = {}) {
  const sent = auth ? tokens.access : null;
  const headers = {};
  if (sent) headers.Authorization = `Bearer ${sent}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }

  let res;
  try {
    res = await fetch(API_BASE + path, { method, headers, body: payload, signal: timeoutSignal(timeout ?? (form ? UPLOAD_TIMEOUT : TIMEOUT)) });
  } catch (e) {
    throw unreachable(e);
  }

  if (res.status === 401 && sent && retry) {
    const again = (extra) => http(path, { method, body, form, timeout, retry: false, ...extra });
    const next = await recover(sent);
    if (next === "retry") return again();
    if (next === "down") {
      if (method !== "GET") throw unreachable();
      // Public pages can still load without the token. A 401 here only means the
      // endpoint needs a login we couldn't check, which is not the same as signed out.
      try { return await again({ auth: false }); }
      catch (e) { throw e.status === 401 ? unreachable() : e; }
    }
    if (method === "GET") return again({ auth: false });
  }
  if (res.status === 204) return null;
  let text;
  try { text = await res.text(); } catch (e) { throw unreachable(e); }
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 403 && (data?.code === "mfa_required" || data?.code === "google_required") && sent) {
    tokens.clear();
    window.dispatchEvent(new Event("auth:expired"));
  }
  if (!res.ok) {
    const limited = res.status === 429 && data?.code !== "account_locked";
    throw new ApiError(limited ? rateLimited(res, data) : readError(data, res.status), res.status, data);
  }
  return data;
}
