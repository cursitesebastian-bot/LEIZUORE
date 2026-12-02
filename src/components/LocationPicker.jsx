"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Button, Input, Notice, Select, Sheet } from "@/components/ui";
import { CheckIcon, ChevronIcon, CrosshairIcon, PinIcon } from "@/components/ui/icons";
import { listings } from "@/lib/api";
import { useApi } from "@/lib/api/hooks";
import { fallbackAreas } from "@/data/areas";
import { nepalLocations } from "@/data/nepalLocations";
import { getLocationCoordinates } from "@/data/trending";
import { areaToLocation, gpsToLocation, sameLocation, shortLabel } from "@/lib/location";
import { useLocation } from "./LocationContext";
import styles from "./LocationPicker.module.css";

let areasRequest = null; // one shared request: the list rarely changes and the API caches it too
function fetchAreas() {
  areasRequest ??= listings.areas().catch((error) => {
    areasRequest = null;
    throw error;
  });
  return areasRequest;
}

function usableAreas(data) {
  const list = Array.isArray(data) ? data : (data?.items ?? data?.areas);
  const areas = (Array.isArray(list) ? list : []).filter(
    (area) => area && typeof area.label === "string" && Number.isFinite(area.lat) && Number.isFinite(area.lng),
  );
  return areas.length ? areas : null;
}

function geolocationMessage(error) {
  if (typeof window !== "undefined" && window.isSecureContext === false) {
    return "Your browser only shares location on secure (https) pages. Pick an area below instead.";
  }
  switch (error?.code) {
    case 1:
      return "Location is blocked for this site. Allow it in your browser settings, or pick an area below.";
    case 2:
      return "We couldn't work out where you are. Try again in a better spot, or pick an area below.";
    case 3:
      return "That took too long. Try again, or pick an area below.";
    default:
      return "We couldn't get your location. Pick an area below instead.";
  }
}

/** The location button in the navbar. The dialog itself is <LocationDialog /> (mounted once in the root layout). */
export default function LocationPicker() {
  const { location, openPicker, pickerOpen } = useLocation();
  return (
    <button
      type="button"
      className={styles.trigger}
      aria-haspopup="dialog"
      aria-expanded={pickerOpen}
      aria-label={location ? `Location: ${location.label}. Change location` : "Choose your location"}
      onClick={openPicker}
    >
      <PinIcon size={15} />
      <span>{location ? shortLabel(location) : "Set location"}</span>
    </button>
  );
}

/** Bottom sheet on phones, dialog on desktop. Open it with useLocation().openPicker(). */
export function LocationDialog() {
  const { location, clearLocation, pickerOpen, pickerHint, closePicker } = useLocation();
  return (
    <Sheet
      open={pickerOpen}
      onClose={closePicker}
      title="Choose your location"
      description="We use it to show what's near you. It stays in this browser."
      footer={
        location && (
          <Button
            variant="quiet"
            onClick={() => {
              clearLocation();
              closePicker();
            }}
          >
            Clear location
          </Button>
        )
      }
    >
      <LocationPanel onDone={closePicker} hint={pickerHint} />
    </Sheet>
  );
}

function LocationPanel({ onDone, hint }) {
  const { location, saveLocation } = useLocation();
  const [query, setQuery] = useState("");
  const [gps, setGps] = useState({ status: "idle", message: "" });
  const [otherOpen, setOtherOpen] = useState(false);
  const [labelOnly, setLabelOnly] = useState(null);
  const alive = useRef(true);
  const otherId = useId();
  const { data } = useApi(() => fetchAreas(), []);
  const areas = useMemo(() => usableAreas(data) ?? fallbackAreas, [data]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const needle = query.trim().toLowerCase();
  const matches = needle ? areas.filter((area) => area.label.toLowerCase().includes(needle)) : areas;

  function choose(area) {
    saveLocation(areaToLocation(area));
    onDone();
  }

  function locateMe() {
    if (!("geolocation" in navigator)) {
      setGps({ status: "error", message: "This browser can't share your location. Pick an area below instead." });
      return;
    }
    setGps({ status: "locating", message: "" });
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (!alive.current) return;
        saveLocation(gpsToLocation({ lat: coords.latitude, lng: coords.longitude }, areas));
        onDone();
      },
      (error) => {
        if (alive.current) setGps({ status: "error", message: geolocationMessage(error) });
      },
      { enableHighAccuracy: false, timeout: 12_000, maximumAge: 5 * 60 * 1000 },
    );
  }

  if (labelOnly) {
    return (
      <div className={styles.stack}>
        <Notice tone="info" title={`Saved ${labelOnly}`}>
          We don&apos;t know where this place is on the map yet, so we&apos;ll keep showing everything and won&apos;t show
          distances.
        </Notice>
        <Button onClick={onDone}>Done</Button>
      </div>
    );
  }

  return (
    <div className={styles.stack}>
      {hint && <Notice tone="info">{hint}</Notice>}
      <Button
        variant="secondary"
        fullWidth
        loading={gps.status === "locating"}
        onClick={locateMe}
        data-autofocus
      >
        {gps.status !== "locating" && <CrosshairIcon size={18} />}
        {gps.status === "locating" ? "Finding you…" : "Use my current location"}
      </Button>
      {gps.status === "error" && (
        <Notice tone="warn" role="alert">
          {gps.message}
        </Notice>
      )}

      <Input
        label="Search an area"
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Pulchowk, Thamel, Boudha…"
        autoComplete="off"
        enterKeyHint="search"
      />

      {matches.length > 0 ? (
        <ul className={styles.list} aria-label="Areas">
          {matches.map((area) => {
            const current = sameLocation(areaToLocation(area), location);
            return (
              <li key={area.label}>
                <button
                  type="button"
                  className={styles.option}
                  aria-current={current ? "true" : undefined}
                  onClick={() => choose(area)}
                >
                  <span>{area.label}</span>
                  {current && <CheckIcon size={18} />}
                </button>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className={styles.empty} role="status">
          No area matches &ldquo;{query.trim()}&rdquo;. Try another spelling, or use Other places.
        </p>
      )}

      <div className={styles.other}>
        <button
          type="button"
          className={styles.otherToggle}
          aria-expanded={otherOpen}
          aria-controls={otherId}
          onClick={() => setOtherOpen((open) => !open)}
        >
          <span>Other places in Nepal</span>
          <ChevronIcon size={18} direction={otherOpen ? "up" : "down"} />
        </button>
        {otherOpen && (
          <div id={otherId}>
            <OtherPlaces
              onSaved={(next) => {
                if (next.lat === undefined) setLabelOnly(next.label);
                else onDone();
              }}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function OtherPlaces({ onSaved }) {
  const { saveLocation } = useLocation();
  const [draft, setDraft] = useState({ province: "", district: "", city: "" });
  const [error, setError] = useState("");
  const districts = draft.province ? nepalLocations[draft.province] : [];
  const city = draft.city.trim();
  const canSave = Boolean(draft.province && districts.includes(draft.district) && city);

  function submit(event) {
    event.preventDefault();
    if (!canSave) return;
    const coordinates = getLocationCoordinates({ city, district: draft.district });
    try {
      const saved = saveLocation({
        label: `${city}, ${draft.district}`,
        province: draft.province,
        district: draft.district,
        city,
        ...(coordinates ? { lat: coordinates.lat, lng: coordinates.lng } : {}),
      });
      onSaved(saved);
    } catch {
      setError("We couldn't save your location. Please try again.");
    }
  }

  return (
    <form className={styles.form} onSubmit={submit}>
      <Select
        label="Province"
        value={draft.province}
        onChange={(event) => setDraft({ province: event.target.value, district: "", city: draft.city })}
      >
        <option value="">Select province</option>
        {Object.keys(nepalLocations).map((province) => (
          <option key={province} value={province}>
            {province}
          </option>
        ))}
      </Select>
      <Select
        label="District"
        value={draft.district}
        disabled={!draft.province}
        onChange={(event) => setDraft({ ...draft, district: event.target.value })}
      >
        <option value="">Select district</option>
        {districts.map((district) => (
          <option key={district} value={district}>
            {district}
          </option>
        ))}
      </Select>
      <Input
        label="City or municipality"
        value={draft.city}
        autoComplete="address-level2"
        placeholder="e.g. Pokhara"
        onChange={(event) => setDraft({ ...draft, city: event.target.value })}
      />
      {error && <Notice tone="error">{error}</Notice>}
      <Button type="submit" disabled={!canSave}>
        Save place
      </Button>
    </form>
  );
}
