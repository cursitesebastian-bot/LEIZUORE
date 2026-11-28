const TZ = "Asia/Kathmandu";
const NPT_OFFSET_MIN = 345; // UTC+05:45, no daylight saving

export const formatNpr = (n) => `Rs ${Number(n ?? 0).toLocaleString("en-IN")}`;

export function formatWhen(iso, { withTime = true } = {}) {
  if (!iso) return "Date not set";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ,
    weekday: "short",
    day: "numeric",
    month: "short",
    ...(withTime ? { hour: "numeric", minute: "2-digit", hour12: true } : {}),
  }).format(new Date(iso));
}

/** ISO (UTC) -> value for <input type="datetime-local">, shown in Kathmandu time. */
export function isoToInput(iso) {
  if (!iso) return "";
  return new Date(new Date(iso).getTime() + NPT_OFFSET_MIN * 60000).toISOString().slice(0, 16);
}

/** <input type="datetime-local"> value (Kathmandu time) -> ISO with offset. */
export function inputToIso(value) {
  return value ? `${value}:00+05:45` : null;
}

export const CATEGORIES = [
  { value: "fitness", label: "Fitness" },
  { value: "shows", label: "Shows" },
  { value: "bites", label: "Bites" },
  { value: "activities", label: "Activities" },
  { value: "nightlife", label: "Nightlife" },
  { value: "outdoors", label: "Outdoors" },
];

export const ORGANIZER_TYPES = [
  { value: "club", label: "Club" },
  { value: "venue", label: "Venue" },
  { value: "restaurant", label: "Restaurant" },
  { value: "promoter", label: "Promoter" },
  { value: "individual", label: "Individual" },
];

export const STATUS_LABELS = {
  draft: "Draft",
  in_review: "In review",
  live: "Live",
  ended: "Ended",
  cancelled: "Cancelled",
  rejected: "Rejected",
};
