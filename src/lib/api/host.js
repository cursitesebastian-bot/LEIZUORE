import { request, upload } from "./client";

// D4/D5. The host area (signed in). `hostId` is a Membership.host_id from `useAuth().memberships`.
// Staff can read the check-in, scan and listing-list calls; everything else needs the owner.
// Every function takes an optional last `opts` ({ signal, timeoutMs }).

const authed = (opts, extra) => ({ ...opts, ...extra, auth: true });
const id = encodeURIComponent;

// ---- host level

/** POST /hosts: onboarding. The caller becomes the owner. @returns {Promise<import("./types").HostPrivate>} */
export function createHost(body, opts) {
  return request("/hosts", authed(opts, { method: "POST", body }));
}

/** @returns {Promise<import("./types").HostPrivate>} */
export function getHost(hostId, opts) {
  return request(`/hosts/${id(hostId)}`, authed(opts));
}

export function updateHost(hostId, patch, opts) {
  return request(`/hosts/${id(hostId)}`, authed(opts, { method: "PATCH", body: patch }));
}

/** @param {{doc_type: "pan"|"vat"|"national_id"|"citizenship", doc_number: string, document_key: string}} body */
export function submitVerification(hostId, body, opts) {
  return request(`/hosts/${id(hostId)}/verification`, authed(opts, { method: "POST", body }));
}

/** @returns {Promise<import("./types").HostDashboard>} */
export function dashboard(hostId, opts) {
  return request(`/hosts/${id(hostId)}/dashboard`, authed(opts));
}

/**
 * GET /hosts/{hostId}/listings
 * @param {{status?: string, q?: string, limit?: number, cursor?: string}} [params]
 * @returns {Promise<import("./types").Page<import("./types").HostListingRow>>}
 */
export function listings(hostId, params, opts) {
  return request(`/hosts/${id(hostId)}/listings`, authed(opts, { query: params }));
}

/** POST /hosts/{hostId}/listings: a draft (only `category` is required). @returns {Promise<import("./types").HostListing>} */
export function createListing(hostId, body, opts) {
  return request(`/hosts/${id(hostId)}/listings`, authed(opts, { method: "POST", body }));
}

/** Ended and cancelled listings. @returns {Promise<import("./types").Page<import("./types").HostListingRow>>} */
export function archive(hostId, params, opts) {
  return request(`/hosts/${id(hostId)}/archive`, authed(opts, { query: params }));
}

// ---- team and payouts

export function team(hostId, opts) {
  return request(`/hosts/${id(hostId)}/team`, authed(opts));
}

/** Adds a staff member (scan only). @param {{name?: string, phone?: string, email?: string}} body */
export function addTeamMember(hostId, body, opts) {
  return request(`/hosts/${id(hostId)}/team`, authed(opts, { method: "POST", body }));
}

export function removeTeamMember(hostId, memberId, opts) {
  return request(`/hosts/${id(hostId)}/team/${id(memberId)}`, authed(opts, { method: "DELETE", as: "none" }));
}

/** @returns {Promise<{balance: {available_npr: number, in_hold_npr: number, requested_npr: number, paid_npr: number, min_payout_npr: number, hold_hours: number}, items: import("./types").PayoutRequest[]}>} */
export function payouts(hostId, opts) {
  return request(`/hosts/${id(hostId)}/payouts`, authed(opts));
}

/** 409 insufficient_balance | below_minimum. @param {{amount_npr: number, method: "bank"|"khalti"|"esewa", account: object}} body */
export function requestPayout(hostId, body, opts) {
  return request(`/hosts/${id(hostId)}/payouts`, authed(opts, { method: "POST", body }));
}

// ---- one listing

/** @returns {Promise<import("./types").HostListing>} */
export function getListing(listingId, opts) {
  return request(`/host/listings/${id(listingId)}`, authed(opts));
}

/** Partial update (drafts are lenient, so this is also the autosave call). */
export function updateListing(listingId, patch, opts) {
  return request(`/host/listings/${id(listingId)}`, authed(opts, { method: "PATCH", body: patch }));
}

/** 422 listing_incomplete (field details) | 403 host_not_verified. @returns {Promise<{status: "published"|"in_review", listing: import("./types").HostListing}>} */
export function publish(listingId, opts) {
  return request(`/host/listings/${id(listingId)}/publish`, authed(opts, { method: "POST" }));
}

export function pause(listingId, opts) {
  return request(`/host/listings/${id(listingId)}/pause`, authed(opts, { method: "POST" }));
}

export function resume(listingId, opts) {
  return request(`/host/listings/${id(listingId)}/resume`, authed(opts, { method: "POST" }));
}

/** New draft copy titled "... (copy)". */
export function duplicate(listingId, opts) {
  return request(`/host/listings/${id(listingId)}/duplicate`, authed(opts, { method: "POST" }));
}

/** Cancels every booking, queues full refunds and notifies attendees. */
export function cancelListing(listingId, { reason } = {}, opts) {
  return request(`/host/listings/${id(listingId)}/cancel`, authed(opts, { method: "POST", body: reason ? { reason } : {} }));
}

/** Soft delete. 409 future_bookings: cancel it first. */
export function deleteListing(listingId, opts) {
  return request(`/host/listings/${id(listingId)}`, authed(opts, { method: "DELETE", as: "none" }));
}

/** @param {{q?: string, status?: string, slot_id?: string, limit?: number, cursor?: string}} [params] */
export function bookings(listingId, params, opts) {
  return request(`/host/listings/${id(listingId)}/bookings`, authed(opts, { query: params }));
}

/** Same filters as `bookings`. Resolves to a Blob (CSV): save it with an <a download> link. */
export function bookingsCsv(listingId, params, opts) {
  return request(`/host/listings/${id(listingId)}/bookings.csv`, authed(opts, { query: params, as: "blob" }));
}

/** @param {{message: string, channel: "sms"|"email"|"both", slot_id?: string}} body @returns {Promise<{recipients: number}>} */
export function announce(listingId, body, opts) {
  return request(`/host/listings/${id(listingId)}/announce`, authed(opts, { method: "POST", body }));
}

// ---- door: check-in and scanning (staff ok)

/** Minimal event identities only; no financial data is returned to staff. */
export function scanListings(hostId, params, opts) {
  return request(`/hosts/${id(hostId)}/scan-listings`, authed(opts, { query: params }));
}

/** The check-in screen state (poll every 5 s). `q` is a name or phone fragment. */
export function checkin(listingId, { slot_id, q } = {}, opts) {
  return request(`/host/listings/${id(listingId)}/checkin`, authed(opts, { query: { slot_id, q } }));
}

/** One scan = one atomic check-in. Always HTTP 200: read `result`. @returns {Promise<import("./types").ScanResult>} */
export function scan({ listing_id, token }, opts) {
  return request("/host/scan", authed(opts, { method: "POST", body: { listing_id, token } }));
}

/** Manual check-in from the attendee list (same rules and result as `scan`). */
export function checkInTicket(ticketId, opts) {
  return request(`/host/tickets/${id(ticketId)}/check-in`, authed(opts, { method: "POST" }));
}

// ---- uploads (D5)

/**
 * POST /uploads/image. JPEG, PNG or WebP up to 5 MB. `document` is private: no `url`, only `key`.
 * @param {File|Blob} file
 * @param {"cover"|"gallery"|"logo"|"menu"|"document"} kind  crop covers to 16:10 in the browser first
 * @returns {Promise<{url: string|null, width: number, height: number, key: string}>}
 */
export function uploadImage(file, kind, opts) {
  const form = new FormData();
  form.append("file", file);
  return upload("/uploads/image", form, { ...opts, query: { kind } });
}
