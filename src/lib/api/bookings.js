import { newIdempotencyKey, request } from "./client";

// D2/D3. Bookings (signed in).

/**
 * GET /me/bookings. Pending bookings are included while their hold is alive.
 * @param {{scope?: "upcoming"|"past"|"all", limit?: number, cursor?: string}} [params]
 * @returns {Promise<import("./types").Page<import("./types").Booking>>}
 */
export function mine({ scope, limit, cursor } = {}, opts) {
  return request("/me/bookings", { ...opts, query: { scope, limit, cursor }, auth: true });
}

/**
 * POST /bookings. Free total -> confirmed with tickets; paid -> pending with a 10 minute hold.
 * Create ONE `idempotencyKey` per user attempt (`newIdempotencyKey()`) and pass the same key when retrying,
 * so a double tap or a flaky connection never books twice.
 * Errors: 409 sold_out | limit_reached | slot_unavailable | sales_closed, 403 host_not_verified, 422.
 * @param {{listing_id: string, slot_id: string, items: {ticket_type_id: string, quantity: number}[], party_size?: number}} body
 * @param {{idempotencyKey?: string, signal?: AbortSignal}} [opts]
 * @returns {Promise<import("./types").Booking>}
 */
export function create(body, { idempotencyKey = newIdempotencyKey(), ...opts } = {}) {
  return request("/bookings", { ...opts, method: "POST", body, idempotencyKey, auth: true });
}

/** GET /bookings/{id} (owner only; others get 404). @returns {Promise<import("./types").Booking>} */
export function get(id, opts) {
  return request(`/bookings/${encodeURIComponent(id)}`, { ...opts, auth: true });
}

/** POST /bookings/{id}/cancel. 24h+ before the slot: full refund; inside 24h: no refund. 409 cannot_cancel. */
export function cancel(id, opts) {
  return request(`/bookings/${encodeURIComponent(id)}/cancel`, { ...opts, method: "POST", auth: true });
}
