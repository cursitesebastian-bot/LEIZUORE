// ZOURE API client. Server-safe: import `useApi` from "@/lib/api/hooks" in client components.
//
//   import { listings, saved, ApiError, newIdempotencyKey } from "@/lib/api";
//   const { items, next_cursor, scope } = await listings.list({ category: "events", ...locationParams(loc) }, { signal });
//
// One namespace per area, each function mirrors one endpoint of docs/api-contract.md.
// Response shapes are JSDoc typedefs in ./types.js.

export {
  API_BASE,
  SESSION_KEY,
  ApiError,
  fieldErrors,
  newIdempotencyKey,
  request,
  upload,
  hasSession,
  onSessionEvent,
  readStoredSession,
  setSession,
  clearSession,
  updateSessionUser,
  refreshSession,
} from "./client";

export * as auth from "./auth";
export * as me from "./me";
export * as listings from "./listings";
export * as saved from "./saved";
export * as bookings from "./bookings";
export * as payments from "./payments";
export * as host from "./host";
export * as admin from "./admin";
