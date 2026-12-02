// Auth state outside React: one small store that AuthProvider subscribes to.
// It follows the API client's session events, so a refresh, a sign-in from the login modal, an expired
// session or a sign-out in another tab all end up here.

import { ApiError, SESSION_KEY, auth as authApi, clearSession, hasSession, onSessionEvent, readStoredSession } from "@/lib/api";

/** status: "loading" (checking the saved session) | "anon" | "ready". `stale` = cached user shown while offline. */
const LOADING = Object.freeze({ status: "loading", user: null });
let state = LOADING;
let started = false;
const listeners = new Set();

function set(next) {
  state = next;
  listeners.forEach((listener) => listener());
}

export function subscribeAuth(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const getAuthState = () => state;
export const getServerAuthState = () => LOADING;

let loading = null;

function loadUser() {
  loading ??= readUser().finally(() => {
    loading = null;
  });
  return loading;
}

async function readUser() {
  const stored = readStoredSession();
  if (!stored) {
    set({ status: "anon", user: null });
    return;
  }
  // Returning visitors see their avatar at once; the server confirms a moment later.
  if (stored.user && state.status !== "ready") set({ status: "ready", user: stored.user, stale: true });
  try {
    await authApi.me(); // fires a "session" event with the fresh user
  } catch (error) {
    const offline = error instanceof ApiError && error.status === 0;
    if (offline) {
      if (!stored.user) set({ status: "anon", user: null });
    } else if (!hasSession()) {
      set({ status: "anon", user: null });
    }
  }
}

/** Start once, from AuthProvider. Safe to call again. */
export function startAuth() {
  if (typeof window === "undefined") return;
  if (!started) {
    started = true;
    onSessionEvent((event) => {
      if (event.type === "session" && event.user) set({ status: "ready", user: event.user });
      if (event.type === "ended") set({ status: "anon", user: null });
    });
    window.addEventListener("storage", (event) => {
      if (event.key !== SESSION_KEY) return;
      if (event.newValue === null) clearSession("signed-out");
      else if (state.status !== "ready") loadUser();
    });
    window.addEventListener("online", () => {
      if (state.status !== "ready" || state.stale) loadUser();
    });
  }
  loadUser();
}

export async function signOut() {
  await authApi.logout();
}

/** Re-read GET /auth/me (after becoming a host, editing the profile...). Throws ApiError on failure. */
export function refreshUser() {
  return authApi.me();
}
