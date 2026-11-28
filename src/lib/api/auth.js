import { clearSession, readStoredSession, refreshSession, request, setSession, updateSessionUser } from "./client";

// D2. Auth. Phone numbers: Nepali mobile (98XXXXXXXX). The API normalises to +977.
// Every function takes an optional last `opts` ({ signal, timeoutMs, init }).

/**
 * Send a 6-digit code. Rate limit: 3 per identifier per 10 minutes (429 `rate_limited`).
 * @param {{channel: import("./types").Channel, identifier: string}} body
 * @returns {Promise<{expires_in: number}>}
 */
export function requestOtp({ channel, identifier }, opts) {
  return request("/auth/otp/request", { ...opts, method: "POST", body: { channel, identifier } });
}

/**
 * Check the code and sign in (creates the account on first use). Stores the session.
 * Errors: 400 `otp_invalid` (message says how many tries are left), 400 `otp_expired`, 429 `otp_locked`.
 * @param {{channel: import("./types").Channel, identifier: string, code: string, name?: string}} body
 * @returns {Promise<import("./types").AuthResponse>}
 */
export async function verifyOtp({ channel, identifier, code, name }, opts) {
  const body = { channel, identifier, code };
  if (name) body.name = name;
  const auth = await request("/auth/otp/verify", { ...opts, method: "POST", body });
  setSession(auth);
  return auth;
}

/** Swap the refresh token for a new pair. The client does this by itself on 401; rarely needed directly. */
export const refresh = refreshSession;

/** Sign out: revokes the refresh token (best effort) and always clears the local session. */
export async function logout() {
  const stored = readStoredSession();
  try {
    if (stored?.refresh_token) {
      await request("/auth/logout", { method: "POST", body: { refresh_token: stored.refresh_token }, as: "none", timeoutMs: 8000 });
    }
  } catch {
    // the token expires on its own; the device is signed out either way
  } finally {
    clearSession("signed-out");
  }
}

/**
 * GET /auth/me. Also refreshes the cached user used by the navbar.
 * @returns {Promise<import("./types").Me>}
 */
export async function me(opts) {
  const user = await request("/auth/me", { ...opts, auth: true });
  updateSessionUser(user);
  return user;
}
