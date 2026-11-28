// Pure formatting helpers for ZOURE (safe on server and client).
// Every date is shown in Asia/Kathmandu (NPT, UTC+5:45) whatever the device timezone is.
// Never call these with `new Date()` / `Date.now()` during render (Cache Components
// forbids it); pass API timestamps in, and pass `now` from an effect or event handler.

export const TIME_ZONE = "Asia/Kathmandu";

/** Sunday first, same keys as `schedule.hours` in the API (`sun`...`sat`). */
export const weekdayKeys = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];

export const weekdayLabels = {
  sun: "Sunday",
  mon: "Monday",
  tue: "Tuesday",
  wed: "Wednesday",
  thu: "Thursday",
  fri: "Friday",
  sat: "Saturday",
};

const nprFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const dayFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: TIME_ZONE,
  weekday: "short",
  day: "numeric",
  month: "short",
});
const timeFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: TIME_ZONE,
  hour: "numeric",
  minute: "2-digit",
  hourCycle: "h12",
});
const dateKeyFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
const weekdayFormat = new Intl.DateTimeFormat("en-US", { timeZone: TIME_ZONE, weekday: "short" });

function toDate(value) {
  if (value === null || value === undefined || value === "") return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function partsOf(format, date) {
  const parts = {};
  for (const part of format.formatToParts(date)) parts[part.type] = part.value;
  return parts;
}

/** 1200 -> "Rs 1,200". Lakh grouping for big numbers (Rs 12,00,000), the way Nepal writes them. */
export function formatNpr(amount) {
  const value = Number(amount);
  if (amount === null || amount === undefined || amount === "" || !Number.isFinite(value)) return "";
  const rounded = Math.round(value);
  return `${rounded < 0 ? "-" : ""}Rs ${nprFormat.format(Math.abs(rounded))}`;
}

/** "Free" | "from Rs 500" | null (no tickets yet, so we say nothing rather than guess). */
export function formatPriceFrom({ price_from_npr: price, is_free: isFree } = {}) {
  if (isFree) return "Free";
  if (price === null || price === undefined) return null;
  return price === 0 ? "Free" : `from ${formatNpr(price)}`;
}

/** "2026-12-05" for the Kathmandu calendar day of an instant. */
export function kathmanduDate(value) {
  const date = toDate(value);
  if (!date) return "";
  const { year, month, day } = partsOf(dateKeyFormat, date);
  return `${year}-${month}-${day}`;
}

/** Saturday through Sunday in Kathmandu, with an exclusive Monday end. */
export function kathmanduWeekend(value) {
  const day = kathmanduDate(value);
  if (!day) return null;
  const [year, month, date] = day.split("-").map(Number);
  const current = new Date(Date.UTC(year, month - 1, date));
  const weekday = current.getUTCDay();
  const delta = weekday === 0 ? -1 : 6 - weekday;
  const saturday = new Date(current.getTime() + delta * 86400000);
  const monday = new Date(saturday.getTime() + 2 * 86400000);
  return { from: `${saturday.toISOString().slice(0, 10)}T00:00:00+05:45`, to: `${monday.toISOString().slice(0, 10)}T00:00:00+05:45` };
}

/** "sun" ... "sat" for the Kathmandu weekday of an instant. */
export function weekdayKey(value) {
  const date = toDate(value);
  return date ? weekdayFormat.format(date).slice(0, 3).toLowerCase() : "";
}

function dayDifference(a, b) {
  const [ay, am, ad] = kathmanduDate(a).split("-").map(Number);
  const [by, bm, bd] = kathmanduDate(b).split("-").map(Number);
  return Math.round((Date.UTC(ay, am - 1, ad) - Date.UTC(by, bm - 1, bd)) / 86400000);
}

/** "Fri, 5 Dec". With `now` (a Date from an effect/handler) it says "Today" / "Tomorrow". */
export function formatDay(value, { now } = {}) {
  const date = toDate(value);
  if (!date) return "";
  const reference = toDate(now);
  if (reference) {
    const diff = dayDifference(date, reference);
    if (diff === 0) return "Today";
    if (diff === 1) return "Tomorrow";
  }
  const { weekday, day, month } = partsOf(dayFormat, date);
  return `${weekday}, ${day} ${month}`;
}

/** "6:30 PM" */
export function formatTime(value) {
  const date = toDate(value);
  if (!date) return "";
  const { hour, minute, dayPeriod } = partsOf(timeFormat, date);
  return `${hour}:${minute} ${dayPeriod}`;
}

/**
 * "Fri, 5 Dec · 6:30 PM", or "Fri, 5 Dec · 6:30 PM-9:00 PM" when `endsAt` is the same day.
 * Pass `now` to get "Today" / "Tomorrow" instead of the date.
 */
export function formatWhen(startsAt, { endsAt, now } = {}) {
  const start = toDate(startsAt);
  if (!start) return "";
  let text = `${formatDay(start, { now })} · ${formatTime(start)}`;
  const end = toDate(endsAt);
  if (end && end > start && kathmanduDate(end) === kathmanduDate(start)) text += `-${formatTime(end)}`;
  return text;
}

/** 1.2 -> "1.2 km away", 0.35 -> "350 m away", null -> null (no location, no label). */
export function formatDistance(km, { away = true } = {}) {
  if (km === null || km === undefined || !Number.isFinite(Number(km))) return null;
  const value = Number(km);
  const suffix = away ? " away" : "";
  const metres = Math.max(50, Math.round((value * 1000) / 50) * 50);
  if (metres < 1000) return `${metres} m${suffix}`;
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} km${suffix}`;
}

/** Event size from how many people are going or the seats on sale: Intimate <50, Medium <300, Large <1000, Huge. */
export function sizeLabel(going = 0, capacity = 0) {
  const size = Math.max(Number(going) || 0, Number(capacity) || 0);
  if (size >= 1000) return "Huge";
  if (size >= 300) return "Large";
  if (size >= 50) return "Medium";
  return "Intimate";
}

/** 1250 -> "1.2k", 120 -> "120" */
export function formatCount(count) {
  const value = Number(count) || 0;
  return value >= 1000 ? `${(Math.floor(value / 100) / 10).toString().replace(/\.0$/, "")}k` : String(value);
}

export function pluralize(count, one, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

/** First letter for avatars and image placeholders. */
export function initialOf(value) {
  const letter = String(value ?? "").trim().charAt(0);
  return letter ? letter.toUpperCase() : "Z";
}
