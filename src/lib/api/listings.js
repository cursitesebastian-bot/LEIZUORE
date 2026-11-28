import { request } from "./client";

// D1. Public reads: no auth, no custom headers (so the browser skips the CORS preflight).
// Every function takes an optional last `opts` ({ signal, timeoutMs, init }).

/**
 * GET /listings. Send `lat` + `lng` together (see `locationParams()`), or neither to get everything.
 * Params: category, subtype, kind, q, radius_km, from, to, date, free, price_min, price_max, area, sort
 * (trending | distance | soonest | price_asc | price_desc), limit (max 50), cursor, include_online,
 * plus the per-category filters from `schema()` (difficulty, level, cuisine, price_range, open_now, ...).
 * Arrays become comma lists.
 * @returns {Promise<import("./types").ListingPage>}
 */
export function list(params, opts) {
  return request("/listings", { ...opts, query: params });
}

/** GET /listings/{slug}. 404 unless published. @returns {Promise<import("./types").ListingDetail>} */
export function detail(slug, opts) {
  return request(`/listings/${encodeURIComponent(slug)}`, opts);
}

/**
 * GET /listings/{slug}/slots. Dates are Kathmandu calendar days (YYYY-MM-DD); default today..+6, max 31 days.
 * @returns {Promise<{slots: import("./types").Slot[], timezone: string}>}
 */
export function slots(slug, { from, to } = {}, opts) {
  return request(`/listings/${encodeURIComponent(slug)}/slots`, { ...opts, query: { from, to } });
}

/**
 * GET /hosts/by-slug/{slug}: the public host page.
 * @returns {Promise<{host: import("./types").HostCard & Record<string, unknown>, listings: {upcoming: import("./types").ListingCard[], always_on: import("./types").ListingCard[]}}>}
 */
export function hostPage(slug, opts) {
  return request(`/hosts/by-slug/${encodeURIComponent(slug)}`, opts);
}

/** GET /meta/listing-schema: categories, subtypes, field specs and filter specs. */
export function schema(opts) {
  return request("/meta/listing-schema", opts);
}

/** GET /meta/areas: areas with coordinates for the location picker. @returns {Promise<import("./types").Area[]>} */
export function areas(opts) {
  return request("/meta/areas", opts);
}

/** POST /listings/{id}/report (signed in). Resolves to null (204). */
export function report(listingId, { reason, details }, opts) {
  return request(`/listings/${encodeURIComponent(listingId)}/report`, {
    ...opts,
    method: "POST",
    body: details ? { reason, details } : { reason },
    auth: true,
    as: "none",
  });
}
