import { request } from "./client";

// D2. Saved listings (signed in). PUT and DELETE are idempotent and resolve to null (204).

/** GET /me/saved @returns {Promise<import("./types").Page<import("./types").ListingCard>>} */
export function list({ limit, cursor } = {}, opts) {
  return request("/me/saved", { ...opts, query: { limit, cursor }, auth: true });
}

/** GET /me/saved/ids: every saved listing id (the hearts read this). @returns {Promise<{ids: string[]}>} */
export function ids(opts) {
  return request("/me/saved/ids", { ...opts, auth: true });
}

export function save(listingId, opts) {
  return request(`/me/saved/${encodeURIComponent(listingId)}`, { ...opts, method: "PUT", auth: true, as: "none" });
}

export function unsave(listingId, opts) {
  return request(`/me/saved/${encodeURIComponent(listingId)}`, { ...opts, method: "DELETE", auth: true, as: "none" });
}
