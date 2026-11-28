import { request } from "./client";

// D6. Admin (role "admin" only; others get 403). Every function takes an optional last `opts` ({ signal }).

const authed = (opts, extra) => ({ ...opts, ...extra, auth: true });
const id = encodeURIComponent;

/** @returns {Promise<import("./types").AdminOverview>} */
export function overview(opts) {
  return request("/admin/overview", authed(opts));
}

/** Moderation queue. @param {{status?: string, limit?: number, cursor?: string}} [params] (status defaults to in_review) */
export function listings(params, opts) {
  return request("/admin/listings", authed(opts, { query: params }));
}

export function getListing(listingId, opts) {
  return request(`/admin/listings/${id(listingId)}`, authed(opts));
}

export function approve(listingId, opts) {
  return request(`/admin/listings/${id(listingId)}/approve`, authed(opts, { method: "POST" }));
}

/** `reason` is required (min 10 characters); the host sees it. */
export function reject(listingId, { reason }, opts) {
  return request(`/admin/listings/${id(listingId)}/reject`, authed(opts, { method: "POST", body: { reason } }));
}

/** @param {{verification?: string, limit?: number, cursor?: string}} [params] */
export function hosts(params, opts) {
  return request("/admin/hosts", authed(opts, { query: params }));
}

export function verifyHost(hostId, opts) {
  return request(`/admin/hosts/${id(hostId)}/verify`, authed(opts, { method: "POST" }));
}

export function rejectVerification(hostId, { reason }, opts) {
  return request(`/admin/hosts/${id(hostId)}/reject-verification`, authed(opts, { method: "POST", body: { reason } }));
}

/** @param {{status?: "open"|"resolved"|"dismissed", limit?: number, cursor?: string}} [params] */
export function reports(params, opts) {
  return request("/admin/reports", authed(opts, { query: params }));
}

/** @param {{status: "resolved"|"dismissed", unpublish?: boolean}} body */
export function resolveReport(reportId, body, opts) {
  return request(`/admin/reports/${id(reportId)}/resolve`, authed(opts, { method: "POST", body }));
}

/** @param {{status?: "pending"|"processed"|"failed", limit?: number, cursor?: string}} [params] */
export function refunds(params, opts) {
  return request("/admin/refunds", authed(opts, { query: params }));
}

/** Send the money from the Khalti/eSewa dashboard first, then record its reference. */
export function markRefundProcessed(refundId, { provider_ref }, opts) {
  return request(`/admin/refunds/${id(refundId)}/mark-processed`, authed(opts, { method: "POST", body: { provider_ref } }));
}

/** @param {{status?: "requested"|"approved"|"rejected"|"paid", limit?: number, cursor?: string}} [params] */
export function payouts(params, opts) {
  return request("/admin/payouts", authed(opts, { query: params }));
}

export function approvePayout(payoutId, opts) {
  return request(`/admin/payouts/${id(payoutId)}/approve`, authed(opts, { method: "POST" }));
}

export function rejectPayout(payoutId, { reason }, opts) {
  return request(`/admin/payouts/${id(payoutId)}/reject`, authed(opts, { method: "POST", body: { reason } }));
}

export function markPayoutPaid(payoutId, { reference }, opts) {
  return request(`/admin/payouts/${id(payoutId)}/mark-paid`, authed(opts, { method: "POST", body: { reference } }));
}
