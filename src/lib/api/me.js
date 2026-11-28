import { clearSession, request, updateSessionUser } from "./client";

// D2. The signed-in user's own account. (GET /auth/me is `auth.me()`, bookings are `bookings.mine()`.)

/**
 * PATCH /me
 * @param {{name?: string, default_location?: {label: string, lat: number, lng: number}|null, notification_prefs?: object}} patch
 * @returns {Promise<import("./types").Me>}
 */
export async function update(patch, opts) {
  const user = await request("/me", { ...opts, method: "PATCH", body: patch, auth: true });
  updateSessionUser(user);
  return user;
}

/** Start adding the missing phone or email to the account (sends a code). */
export function requestIdentifier({ channel, identifier }, opts) {
  return request("/me/identifiers/request", { ...opts, method: "POST", body: { channel, identifier }, auth: true });
}

/** Confirm the code from `requestIdentifier`. @returns {Promise<import("./types").Me>} */
export async function verifyIdentifier({ channel, identifier, code }, opts) {
  const user = await request("/me/identifiers/verify", { ...opts, method: "POST", body: { channel, identifier, code }, auth: true });
  updateSessionUser(user);
  return user;
}

/**
 * DELETE /me. Anonymises the account (tickets and money records are kept).
 * 409 `has_upcoming_bookings` / `owns_hosts` come with a plain message.
 */
export async function deleteAccount(opts) {
  await request("/me", { ...opts, method: "DELETE", auth: true, as: "none" });
  clearSession("signed-out");
}
