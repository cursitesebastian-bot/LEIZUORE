// ZOURE API client: a small fetch wrapper for docs/api-contract.md.
// Works in the browser (sessions, refresh) and on the server (public reads only).
//
//   import { listings, ApiError } from "@/lib/api";
//   const page = await listings.list({ category: "events" }, { signal });
//
// Rules it enforces for every call:
//   - JSON in/out, errors always thrown as ApiError { status, code, message, details }
//     (status 0 = network error or timeout).
//   - Public reads send no custom headers (no CORS preflight); `auth: true` calls send
//     `Authorization: Bearer <access token>`.
//   - Access token lives in memory; the refresh token (and a copy of the user) in
//     localStorage under "zoure.session". On 401 the token is refreshed once (single
//     flight, one tab at a time) and the request is retried once.
//   - GET requests retry once on a network failure. Every request times out after 20 s.

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/+$/, "");
export const SESSION_KEY = "zoure.session";

const NETWORK_MESSAGE = "Can't reach ZOURE. Check your connection and try again.";
const TIMEOUT_MESSAGE = "That is taking too long. Check your connection and try again.";
const TIMEOUT_MS = 20_000;
const GET_RETRY_DELAY_MS = 350;
const TOKEN_SKEW_SECONDS = 30;

export class ApiError extends Error {
  /**
   * @param {number} status   HTTP status, or 0 for a network error / timeout
   * @param {string} code     snake_case code from the API (or network_error, timeout, bad_response)
   * @param {string} message  plain sentence, safe to show
   * @param {any} [details]   validation details: [{field, message}] or an object
   * @param {{retryAfter?: number|null}} [extra]  seconds from the Retry-After header (429)
   */
  constructor(status, code, message, details = null, extra = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfter = extra.retryAfter ?? null;
  }
}

/** { "ticket_types.0.price_npr": "message" } from a 422 validation_error. */
export function fieldErrors(error) {
  const result = {};
  if (error instanceof ApiError && Array.isArray(error.details)) {
    for (const item of error.details) {
      if (item?.field && !(item.field in result)) result[item.field] = item.message;
    }
  }
  return result;
}

/** Unique key for POST /bookings and POST /payments/initiate. Create it once per user attempt and reuse it on retries. */
export function newIdempotencyKey() {
  const webCrypto = globalThis.crypto;
  if (webCrypto?.randomUUID) return webCrypto.randomUUID();
  const bytes = new Uint8Array(16);
  webCrypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

// ------------------------------------------------------------------ session

let accessToken = null;
let accessExpiresAt = 0;
let memorySession = null; // only used when localStorage is blocked
const sessionListeners = new Set();

function emit(event) {
  sessionListeners.forEach((listener) => listener(event));
}

/**
 * Listen for session changes. Events: { type: "session", user } (sign-in or refresh)
 * and { type: "ended", reason: "signed-out" | "expired" }.
 */
export function onSessionEvent(listener) {
  sessionListeners.add(listener);
  return () => sessionListeners.delete(listener);
}

/** @returns {{refresh_token: string, user: import("./types").Me|null}|null} */
export function readStoredSession() {
  if (typeof window !== "undefined") {
    try {
      const stored = JSON.parse(window.localStorage.getItem(SESSION_KEY) || "null");
      if (stored && typeof stored.refresh_token === "string") return stored;
    } catch {
      // blocked or corrupt storage: fall through to memory
    }
  }
  return memorySession;
}

function writeStoredSession(value) {
  memorySession = null;
  if (typeof window === "undefined") return;
  try {
    if (value) window.localStorage.setItem(SESSION_KEY, JSON.stringify(value));
    else window.localStorage.removeItem(SESSION_KEY);
  } catch {
    memorySession = value;
  }
}

export function hasSession() {
  return Boolean(readStoredSession()?.refresh_token);
}

/** Store the tokens from /auth/otp/verify or /auth/refresh. */
export function setSession(auth) {
  accessToken = auth.access_token;
  accessExpiresAt = Date.now() + Math.max(0, (auth.expires_in ?? 900) - TOKEN_SKEW_SECONDS) * 1000;
  const user = auth.user ?? readStoredSession()?.user ?? null;
  writeStoredSession({ refresh_token: auth.refresh_token, user });
  emit({ type: "session", user });
}

/** Keep the cached copy of the user fresh (after GET /auth/me or PATCH /me). */
export function updateSessionUser(user) {
  const stored = readStoredSession();
  if (!stored) return;
  writeStoredSession({ ...stored, user });
  emit({ type: "session", user });
}

export function clearSession(reason = "signed-out") {
  accessToken = null;
  accessExpiresAt = 0;
  writeStoredSession(null);
  emit({ type: "ended", reason });
}

let refreshing = null;

/**
 * Swap the refresh token for a new pair. Refresh tokens rotate and work once, so calls in the
 * same tab share one request and other tabs wait for their turn (Web Locks).
 * @returns {Promise<void>}
 */
export function refreshSession() {
  refreshing ??= (async () => {
    const run = () => refreshOnce();
    if (typeof navigator !== "undefined" && navigator.locks?.request) {
      return navigator.locks.request("zoure-refresh", run);
    }
    return run();
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function refreshOnce() {
  const stored = readStoredSession();
  if (!stored?.refresh_token) throw new ApiError(401, "unauthorized", "Please sign in to continue.");

  const timer = withTimeout(undefined, 15_000);
  let response;
  try {
    response = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: stored.refresh_token }),
      signal: timer.signal,
    });
  } catch (error) {
    throw error?.name === "AbortError" && timer.timedOut()
      ? new ApiError(0, "timeout", TIMEOUT_MESSAGE)
      : new ApiError(0, "network_error", NETWORK_MESSAGE);
  } finally {
    timer.cleanup();
  }

  if (!response.ok) {
    const error = await toApiError(response);
    // A rejected token ends the session; a busy or broken server must not sign people out.
    if (response.status >= 400 && response.status < 500 && response.status !== 429) clearSession("expired");
    throw error;
  }
  setSession(await response.json());
}

async function ensureAccessToken() {
  if (accessToken && Date.now() < accessExpiresAt) return accessToken;
  if (!hasSession()) return null;
  await refreshSession();
  return accessToken;
}

// ------------------------------------------------------------------ request

function withTimeout(signal, ms) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, ms);
  const onAbort = () => controller.abort();
  if (signal?.aborted) controller.abort();
  else signal?.addEventListener("abort", onAbort, { once: true });
  return {
    signal: controller.signal,
    timedOut: () => timedOut,
    cleanup() {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    },
  };
}

function delay(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException("Aborted", "AbortError"));
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("Aborted", "AbortError"));
      },
      { once: true },
    );
  });
}

function toQueryString(query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      if (value.length) params.set(key, value.join(","));
    } else {
      params.set(key, String(value));
    }
  }
  return params.toString();
}

const STATUS_MESSAGES = {
  401: "Please sign in to continue.",
  403: "You don't have permission to do that.",
  404: "We couldn't find that.",
  429: "Too many tries. Please wait a moment and try again.",
};

async function toApiError(response) {
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    // proxy error pages and empty bodies are not JSON
  }
  const retryAfter = Number(response.headers.get("Retry-After")) || null;
  const body = payload?.error;
  if (body && typeof body === "object") {
    return new ApiError(
      response.status,
      body.code || "error",
      body.message || STATUS_MESSAGES[response.status] || "Something went wrong. Please try again.",
      body.details ?? null,
      { retryAfter },
    );
  }
  const code = response.status >= 500 ? "server_error" : "error";
  const message =
    STATUS_MESSAGES[response.status] ??
    (response.status >= 500 ? "Something went wrong on our side. Please try again." : "Something went wrong. Please try again.");
  return new ApiError(response.status, code, message, null, { retryAfter });
}

async function parseBody(response, as) {
  if (response.status === 204 || as === "none") return null;
  try {
    if (as === "blob") return await response.blob();
    if (as === "text") return await response.text();
    const text = await response.text();
    return text ? JSON.parse(text) : null;
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError(response.status, "bad_response", "We got an unexpected reply from ZOURE. Please try again.");
  }
}

/**
 * One fetch + read cycle under one timeout. Throws ApiError (or the caller's AbortError).
 */
async function exchange(url, options, token) {
  const { method, body, headers: extraHeaders, signal, idempotencyKey, as, timeoutMs, init } = options;
  const timer = withTimeout(signal, timeoutMs);
  try {
    const headers = { ...extraHeaders };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
    let payload;
    if (body !== undefined && body !== null) {
      if (typeof FormData !== "undefined" && body instanceof FormData) {
        payload = body;
      } else {
        payload = JSON.stringify(body);
        headers["Content-Type"] = "application/json";
      }
    }
    const send = () => fetch(url, { ...init, method, headers, body: payload, signal: timer.signal });

    let response;
    try {
      response = await send();
    } catch (error) {
      const isNetworkFailure = error instanceof TypeError;
      if (!isNetworkFailure || (method !== "GET" && method !== "HEAD")) throw error;
      await delay(GET_RETRY_DELAY_MS, timer.signal);
      response = await send();
    }
    if (!response.ok) throw await toApiError(response);
    return await parseBody(response, as);
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error?.name === "AbortError") {
      if (timer.timedOut()) throw new ApiError(0, "timeout", TIMEOUT_MESSAGE);
      throw error; // the caller aborted: let hooks ignore it
    }
    throw new ApiError(0, "network_error", NETWORK_MESSAGE);
  } finally {
    timer.cleanup();
  }
}

/**
 * @param {string} path  e.g. "/listings" (relative to NEXT_PUBLIC_API_URL)
 * @param {Object} [options]
 * @param {"GET"|"POST"|"PUT"|"PATCH"|"DELETE"} [options.method]
 * @param {Record<string, any>} [options.query]  undefined/null/"" are skipped, arrays become comma lists
 * @param {any} [options.body]                   object (sent as JSON) or FormData (multipart)
 * @param {boolean|"optional"} [options.auth]    true: needs a signed-in user; "optional": token if we have one
 * @param {string} [options.idempotencyKey]      sent as the Idempotency-Key header
 * @param {AbortSignal} [options.signal]         abort on unmount / route change
 * @param {"json"|"text"|"blob"|"none"} [options.as]  how to read the reply (default json; 204 gives null)
 * @param {number} [options.timeoutMs]
 * @param {RequestInit & {next?: object}} [options.init]  extra fetch options (e.g. `{next: {revalidate: 60}}` on the server)
 */
export async function request(path, options = {}) {
  const { query, auth = false, method = "GET", as = "json", timeoutMs = TIMEOUT_MS, ...rest } = options;
  const qs = toQueryString(query);
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}${qs ? `?${qs}` : ""}`;
  const resolved = { ...rest, method, as, timeoutMs };

  let token = null;
  if (auth) {
    try {
      token = await ensureAccessToken();
    } catch (error) {
      if (auth === true) throw error;
    }
    if (!token && auth === true) throw new ApiError(401, "unauthorized", "Please sign in to continue.");
  }

  try {
    return await exchange(url, resolved, token);
  } catch (error) {
    // The access token was rejected: refresh once, then retry once.
    if (!(error instanceof ApiError) || error.status !== 401 || !auth || !token) throw error;
    try {
      await refreshSession();
    } catch (refreshError) {
      if (refreshError instanceof ApiError && refreshError.status === 0) throw refreshError;
      throw error;
    }
    return exchange(url, resolved, accessToken);
  }
}

/** Multipart upload (browser sets the boundary). `form` is a FormData. */
export function upload(path, form, options = {}) {
  return request(path, { timeoutMs: 60_000, ...options, method: "POST", body: form, auth: true });
}
