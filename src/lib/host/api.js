// Typed fetch helpers for the ZOURE backend (/api/v1). Client-side only.
// Access tokens live in memory, the refresh token in localStorage.

const BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
const STORAGE_KEY = "zoure.host.session";

/**
 * @typedef {{id:string, phone:string|null, email:string|null, name:string|null, role:"attendee"|"organizer"|"admin", organizer_id:string|null}} User
 * @typedef {"draft"|"in_review"|"live"|"ended"|"cancelled"|"rejected"} EventStatus
 * @typedef {{id?:string, name:string, price_npr:number, capacity:number, sold?:number, max_per_user:number, sales_start?:string|null, sales_end?:string|null}} TicketType
 * @typedef {{id:string, slug:string, title:string, category:string, status:EventStatus, rejection_reason:string|null, description:string|null, cover_image_url:string|null, gallery_urls:string[], venue_name:string|null, address:string|null, lat:number|null, lng:number|null, is_online:boolean, starts_at:string|null, ends_at:string|null, registration_deadline:string|null, recurrence_rule:string|null, ticket_types:TicketType[], tickets_sold:number, revenue_npr:number, notice:string|null}} OrganizerEvent
 * @typedef {{upcoming_events:number, tickets_sold:number, revenue_npr:number, net_revenue_npr:number, drafts:number, in_review:number, next_event:{id:string, slug:string, title:string, starts_at:string, tickets_sold:number}|null, verification_status:"none"|"pending"|"verified"|"rejected"}} Dashboard
 * @typedef {{id:string, attendee_name:string|null, attendee_phone:string|null, ticket_name:string, quantity:number, status:string, total_npr:number, checked_in_at:string|null, qr_token:string, created_at:string}} BookingRow
 * @typedef {{result:"valid"|"already_used"|"invalid"|"wrong_event", attendee_name?:string, ticket_name?:string, quantity?:number, checked_in_at?:string}} ScanResult
 */

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// ------------------------------------------------------------------ session
let session = null; // { access_token, refresh_token, expires_at, user }
const listeners = new Set();

function readStored() {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "null");
  } catch {
    return null;
  }
}

export function getSession() {
  if (!session) session = readStored();
  return session;
}

export function saveSession(auth) {
  session = {
    access_token: auth.access_token,
    refresh_token: auth.refresh_token,
    expires_at: Date.now() + (auth.expires_in - 30) * 1000,
    user: auth.user ?? session?.user ?? null,
  };
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...session, access_token: undefined }));
  listeners.forEach((fn) => fn(session));
}

export function clearSession() {
  session = null;
  if (typeof window !== "undefined") window.localStorage.removeItem(STORAGE_KEY);
  listeners.forEach((fn) => fn(null));
}

export function onSessionChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

// ------------------------------------------------------------------ core
const NETWORK_MESSAGE = "Can't reach ZOURE. Check your connection and try again.";

async function parseError(res) {
  try {
    const { error } = await res.json();
    return new ApiError(res.status, error?.code ?? "error", error?.message ?? "Something went wrong.", error?.details);
  } catch {
    return new ApiError(res.status, "error", "Something went wrong. Please try again.");
  }
}

let refreshing = null;
async function refreshTokens() {
  // Single-flight: refresh tokens are one-time use, so parallel calls must share one refresh.
  refreshing ??= (async () => {
    const current = getSession();
    if (!current?.refresh_token) throw new ApiError(401, "unauthorized", "Please sign in to continue.");
    let res;
    try {
      res = await fetch(`${BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: current.refresh_token }),
      });
    } catch {
      throw new ApiError(0, "network", NETWORK_MESSAGE);
    }
    if (!res.ok) {
      clearSession();
      throw await parseError(res);
    }
    saveSession(await res.json());
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function send(path, { method = "GET", body, query, auth = true, signal } = {}) {
  const url = new URL(`${BASE}${path}`);
  Object.entries(query ?? {}).forEach(([k, v]) => v !== undefined && v !== "" && v !== null && url.searchParams.set(k, v));

  const attempt = async () => {
    const headers = {};
    const current = getSession();
    if (auth && current) {
      if (!current.access_token || current.expires_at < Date.now()) await refreshTokens();
      headers.Authorization = `Bearer ${getSession().access_token}`;
    }
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    try {
      return await fetch(url, { method, headers, body: isForm || body === undefined ? body : JSON.stringify(body), signal });
    } catch (err) {
      if (err?.name === "AbortError") throw err;
      throw new ApiError(0, "network", NETWORK_MESSAGE);
    }
  };

  let res = await attempt();
  if (res.status === 401 && auth && getSession()?.refresh_token) {
    await refreshTokens();
    res = await attempt();
  }
  if (!res.ok) throw await parseError(res);
  return res;
}

async function json(path, options) {
  const res = await send(path, options);
  return res.status === 204 ? null : res.json();
}

// ------------------------------------------------------------------ endpoints
export const api = {
  /** @param {"phone"|"email"} channel */
  requestOtp: (channel, identifier) => json("/auth/otp/request", { method: "POST", auth: false, body: { channel, identifier } }),
  verifyOtp: async (channel, identifier, code) => {
    const auth = await json("/auth/otp/verify", { method: "POST", auth: false, body: { channel, identifier, code } });
    saveSession(auth);
    return auth.user;
  },
  /** @returns {Promise<User>} */
  me: () => json("/auth/me"),
  logout: async () => {
    const current = getSession();
    try {
      if (current?.refresh_token) await json("/auth/logout", { method: "POST", auth: false, body: { refresh_token: current.refresh_token } });
    } finally {
      clearSession();
    }
  },

  createOrganizer: (body) => json("/organizers", { method: "POST", body }),
  getOrganizer: () => json("/organizers/me"),
  updateOrganizer: (body) => json("/organizers/me", { method: "PATCH", body }),
  /** @param {"cover"|"gallery"|"logo"|"document"} kind @returns {Promise<{url:string|null,key:string}>} */
  uploadImage: (file, kind) => {
    const form = new FormData();
    form.append("file", file);
    return json("/uploads/image", { method: "POST", query: { kind }, body: form });
  },

  /** @returns {Promise<Dashboard>} */
  dashboard: () => json("/organizer/dashboard"),
  /** @returns {Promise<{items:OrganizerEvent[], next_cursor:string|null}>} */
  listEvents: (status) => json("/organizer/events", { query: { status } }),
  /** @returns {Promise<OrganizerEvent>} */
  getEvent: (id) => json(`/organizer/events/${id}`),
  createEvent: (body) => json("/events", { method: "POST", body }),
  updateEvent: (id, body) => json(`/events/${id}`, { method: "PATCH", body }),
  submitEvent: (id) => json(`/events/${id}/submit`, { method: "POST" }),
  duplicateEvent: (id) => json(`/events/${id}/duplicate`, { method: "POST" }),
  cancelEvent: (id) => json(`/events/${id}/cancel`, { method: "POST" }),

  // Added with step 6 on the backend; the screens already show their error state until then.
  /** @returns {Promise<{items:BookingRow[], next_cursor:string|null}>} */
  listBookings: (eventId, query) => json(`/organizer/events/${eventId}/bookings`, { query }),
  bookingsCsv: async (eventId) => (await send(`/organizer/events/${eventId}/bookings`, { query: { format: "csv" } })).blob(),
  /** @returns {Promise<ScanResult>} */
  scan: (qrToken, eventId) => json("/checkin/scan", { method: "POST", body: { qr_token: qrToken, event_id: eventId } }),
};
