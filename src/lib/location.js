// Pure helpers for the visitor's location (safe on server and client).
//
// A location is { label, lat?, lng?, area?, district?, province?, city? }.
// It is stored in localStorage AND in the cookie "zoure.location" (1 year, SameSite=Lax) so a
// server component can read it later: parseLocationCookie(cookieStore.get("zoure.location")?.value).
// Without lat/lng a location is just a label: lists keep showing everything.

import { nepalLocations } from "@/data/nepalLocations";
import { getLocationCoordinates, haversineKm } from "@/data/trending";

export const LOCATION_KEY = "zoure.location";
export const LEGACY_LOCATION_KEY = "leizoure.saved-location"; // { province, district, city } from the first version
export const LOCATION_COOKIE = "zoure.location";
export const LOCATION_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;
export const GPS_LABEL = "Near me";

/** @typedef {{label: string, lat?: number, lng?: number, area?: string, district?: string, province?: string, city?: string}} Location */

const text = (value) => (typeof value === "string" && value.trim() ? value.trim().slice(0, 120) : undefined);
const round = (value) => Math.round(value * 1e4) / 1e4; // about 10 m: plenty, and stable in cache keys

function coordinate(value, limit) {
  const number = typeof value === "string" && value.trim() !== "" ? Number(value) : value;
  return typeof number === "number" && Number.isFinite(number) && Math.abs(number) <= limit ? round(number) : undefined;
}

export function provinceOfDistrict(district) {
  return Object.keys(nepalLocations).find((province) => nepalLocations[province].includes(district));
}

export function hasCoordinates(location) {
  return Number.isFinite(location?.lat) && Number.isFinite(location?.lng);
}

/**
 * Query params for API calls: { lat, lng } or {} when there is no usable position.
 *   listings.list({ category: "events", ...locationParams(location) })
 */
export function locationParams(location) {
  return hasCoordinates(location) ? { lat: location.lat, lng: location.lng } : {};
}

/**
 * Validate anything that claims to be a location (storage, cookie, picker, legacy value).
 * Accepts the old { province, district, city } shape and looks up its coordinates when it can.
 * Returns a clean Location (no undefined keys) or null.
 * @returns {Location|null}
 */
export function normalizeLocation(input) {
  if (!input || typeof input !== "object") return null;

  const area = text(input.area);
  const district = text(input.district);
  const city = text(input.city);
  const label = text(input.label) ?? (city && district ? `${city}, ${district}` : undefined);
  if (!label) return null;

  let lat = coordinate(input.lat, 90);
  let lng = coordinate(input.lng, 180);
  if (lat === undefined || lng === undefined) {
    lat = undefined;
    lng = undefined;
    const known = city && district ? getLocationCoordinates({ city, district }) : null;
    if (known && !input.label) {
      lat = round(known.lat);
      lng = round(known.lng);
    }
  }

  const province = text(input.province) ?? (district ? provinceOfDistrict(district) : undefined);
  const location = { label };
  if (lat !== undefined && lng !== undefined) Object.assign(location, { lat, lng });
  if (area) location.area = area;
  if (district) location.district = district;
  if (province) location.province = province;
  if (city) location.city = city;
  return location;
}

/**
 * An area from GET /meta/areas (or src/data/areas.js) as a Location. `province` and `city` are filled in
 * so the older home sections, which still read province/district/city, keep working.
 */
export function areaToLocation(area) {
  if (!area) return null;
  return normalizeLocation({
    label: area.label,
    area: area.area,
    district: area.district,
    city: area.city ?? area.district,
    province: area.province,
    lat: area.lat,
    lng: area.lng,
  });
}

/** Closest known area within `maxKm` of a point, or null. */
export function nearestArea(point, areas, maxKm = 25) {
  let best = null;
  let bestKm = maxKm;
  for (const area of areas) {
    const km = haversineKm(point, area);
    if (km <= bestKm) {
      best = area;
      bestKm = km;
    }
  }
  return best;
}

/** A GPS fix as a Location ("Near me"). District and city come from the nearest known area when there is one. */
export function gpsToLocation({ lat, lng }, areas = []) {
  const nearby = nearestArea({ lat, lng }, areas);
  return normalizeLocation({
    label: GPS_LABEL,
    lat,
    lng,
    district: nearby?.district,
    city: nearby?.city ?? nearby?.district,
    province: nearby?.province,
  });
}

/** Short text for tight spaces (the navbar button): "Mahalaxmi", "Pokhara", "Near me". */
export function shortLabel(location) {
  if (!location) return "";
  if (location.area) return location.area;
  if (location.label === GPS_LABEL) return GPS_LABEL;
  return location.city ?? location.label;
}

export function sameLocation(a, b) {
  return JSON.stringify(normalizeLocation(a)) === JSON.stringify(normalizeLocation(b));
}

export function serializeLocation(location) {
  return JSON.stringify(location);
}

/** Parse stored JSON (localStorage or cookie value, already URI-decoded). */
export function parseLocation(raw) {
  if (!raw) return null;
  try {
    return normalizeLocation(JSON.parse(raw));
  } catch {
    return null;
  }
}

/** For server components: parseLocationCookie(cookieStore.get("zoure.location")?.value). */
export function parseLocationCookie(value) {
  if (!value) return null;
  try {
    return parseLocation(decodeURIComponent(value));
  } catch {
    return null;
  }
}

/** String to assign to document.cookie (pass null to clear). */
export function locationCookie(location, { secure = false } = {}) {
  const base = `${LOCATION_COOKIE}=${location ? encodeURIComponent(serializeLocation(location)) : ""}; Path=/; SameSite=Lax`;
  return `${base}; Max-Age=${location ? LOCATION_COOKIE_MAX_AGE : 0}${secure ? "; Secure" : ""}`;
}
