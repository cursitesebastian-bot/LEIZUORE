"use client";

import { createContext, useCallback, useContext, useMemo, useEffect, useState, useSyncExternalStore } from "react";
import {
  LEGACY_LOCATION_KEY,
  LOCATION_COOKIE,
  LOCATION_KEY,
  hasCoordinates,
  locationCookie,
  locationParams,
  normalizeLocation,
  parseLocation,
  parseLocationCookie,
  sameLocation,
  serializeLocation,
} from "@/lib/location";

// The visitor's location: { label, lat?, lng?, area?, district?, province?, city? } or null.
// Kept in localStorage and in the "zoure.location" cookie, shared across tabs, never required:
// with no location every list shows everything.
//
//   const { location, saveLocation, clearLocation, openPicker } = useLocation();
//   listings.list({ category: "events", ...locationParams(location) });
//
// Older components that read { province, district, city } keep working: area and GPS locations fill them in.

export { locationParams };

const LocationContext = createContext(null);
const subscribers = new Set();
let snapshotSignature; // what the cached snapshot was parsed from
let snapshot = null;
let memoryLocation; // only used when storage is blocked (undefined = not in use)
const NO_PARAMS = Object.freeze({});

function readSignature() {
  try {
    const current = window.localStorage.getItem(LOCATION_KEY);
    if (current !== null) return `n:${current}`;
    const legacy = window.localStorage.getItem(LEGACY_LOCATION_KEY);
    return legacy !== null ? `l:${legacy}` : "none";
  } catch {
    return "blocked";
  }
}

function getSnapshot() {
  if (memoryLocation !== undefined) return memoryLocation;
  const signature = readSignature();
  if (signature === snapshotSignature) return snapshot;
  snapshotSignature = signature;
  snapshot = signature === "none" || signature === "blocked" ? null : parseLocation(signature.slice(2));
  return snapshot;
}

function getServerSnapshot() {
  return null;
}

function subscribe(callback) {
  subscribers.add(callback);
  window.addEventListener("storage", callback);
  return () => {
    subscribers.delete(callback);
    window.removeEventListener("storage", callback);
  };
}

function notify() {
  subscribers.forEach((callback) => callback());
}

function readCookie() {
  const row = document.cookie.split("; ").find((part) => part.startsWith(`${LOCATION_COOKIE}=`));
  return row ? row.slice(LOCATION_COOKIE.length + 1) : undefined;
}

function writeCookie(location) {
  try {
    document.cookie = locationCookie(location, { secure: window.location.protocol === "https:" });
  } catch {
    // cookies blocked: localStorage still works
  }
}

function persist(location) {
  try {
    window.localStorage.setItem(LOCATION_KEY, serializeLocation(location));
    window.localStorage.removeItem(LEGACY_LOCATION_KEY);
    memoryLocation = undefined;
  } catch {
    memoryLocation = location;
  }
  writeCookie(location);
  notify();
}

/** Save a location. Throws when it is not a usable one. Returns the cleaned location. */
function saveLocation(next) {
  const location = normalizeLocation(next);
  if (!location) throw new Error("Choose a place to save your location.");
  persist(location);
  return location;
}

function clearLocation() {
  try {
    window.localStorage.removeItem(LOCATION_KEY);
    window.localStorage.removeItem(LEGACY_LOCATION_KEY);
    memoryLocation = undefined;
  } catch {
    memoryLocation = null;
  }
  writeCookie(null);
  notify();
}

// On mount: move an old-format value to the new key, and keep the cookie and localStorage in step.
function reconcileStorage() {
  const stored = getSnapshot();
  const fromCookie = parseLocationCookie(readCookie());
  if (stored) {
    if (readSignature().startsWith("l:")) persist(stored);
    else if (!sameLocation(stored, fromCookie)) writeCookie(stored);
  } else if (fromCookie) {
    persist(fromCookie);
  }
}

export function LocationProvider({ children }) {
  const [picker, setPicker] = useState({ open: false, hint: "" });
  // `hint` is an optional sentence shown in the picker ("Choose where you are to filter by distance.").
  // Also safe as an onClick handler: anything that is not { hint: string } is ignored.
  const openPicker = useCallback((options) => setPicker({ open: true, hint: typeof options?.hint === "string" ? options.hint : "" }), []);
  const closePicker = useCallback(() => setPicker({ open: false, hint: "" }), []);

  useEffect(() => {
    reconcileStorage();
  }, []);

  const value = useMemo(
    () => ({ pickerOpen: picker.open, pickerHint: picker.hint, openPicker, closePicker }),
    [picker, openPicker, closePicker],
  );
  return <LocationContext.Provider value={value}>{children}</LocationContext.Provider>;
}

/**
 * @returns {{
 *   location: import("@/lib/location").Location|null,
 *   saveLocation: (location: object) => object,   // throws on an unusable value
 *   clearLocation: () => void,
 *   openPicker: (options?: {hint?: string}) => void, closePicker: () => void,
 *   pickerOpen: boolean, pickerHint: string
 * }}
 * `location` is null on the server and during hydration, then the saved value.
 */
export function useLocation() {
  const context = useContext(LocationContext);
  const location = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

  if (!context) {
    throw new Error("useLocation must be used within a LocationProvider.");
  }

  return { location, saveLocation, clearLocation, ...context };
}

/** { lat, lng } or an empty object, with a stable identity (safe in dependency arrays). */
export function useLocationParams() {
  const { location } = useLocation();
  const lat = location?.lat;
  const lng = location?.lng;
  return useMemo(() => (hasCoordinates({ lat, lng }) ? { lat, lng } : NO_PARAMS), [lat, lng]);
}
