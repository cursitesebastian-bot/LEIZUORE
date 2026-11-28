import { newIdempotencyKey, request } from "./client";

// D3. Payments (signed in). Khalti and eSewa send the browser back to the API, which then redirects to
// /checkout/{bookingId}/result: there is nothing to call for those returns.

/**
 * POST /payments/initiate for a pending booking. Pass the same `idempotencyKey` when retrying.
 * Redirect to `action.url` (type "redirect") or submit a form to it (type "form_post", `action.fields`).
 * @param {{booking_id: string, provider: "khalti"|"esewa"|"mock"}} body
 * @param {{idempotencyKey?: string, signal?: AbortSignal}} [opts]
 * @returns {Promise<import("./types").PaymentInitiation>}
 */
export function initiate(body, { idempotencyKey = newIdempotencyKey(), ...opts } = {}) {
  return request("/payments/initiate", { ...opts, method: "POST", body, idempotencyKey, auth: true });
}

/**
 * POST /payments/{id}/refresh: re-check with the provider (poll this on the result page while pending).
 * @returns {Promise<{status: string, booking: import("./types").Booking}>}
 */
export function refresh(paymentId, opts) {
  return request(`/payments/${encodeURIComponent(paymentId)}/refresh`, { ...opts, method: "POST", auth: true });
}

/** POST /payments/mock/{id}/complete. Only exists when the API runs with PAYMENTS_MODE=mock outside production. */
export function mockComplete(paymentId, outcome, opts) {
  return request(`/payments/mock/${encodeURIComponent(paymentId)}/complete`, {
    ...opts,
    method: "POST",
    body: { outcome },
    auth: true,
  });
}
