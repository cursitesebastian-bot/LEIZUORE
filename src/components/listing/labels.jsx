import { formatCount, formatDistance, formatPriceFrom, formatWhen } from "@/lib/format";
import { cx } from "@/components/ui/cx";
import styles from "./labels.module.css";

// Small facts every listing shows. They take a ListingCard (see docs/api-contract.md) and render
// nothing when the fact is missing, so a card never shows a made-up value.

/** "Free" or "from Rs 500"; nothing when the listing has no tickets yet. */
export function PriceLabel({ listing, className }) {
  const text = formatPriceFrom(listing);
  return text ? <span className={cx(styles.price, className)}>{text}</span> : null;
}

/** "1.2 km away". Only when the API sent a distance (a location was set). Pass `listing` or `km`. */
export function DistanceLabel({ listing, km = listing?.distance_km, className }) {
  const text = formatDistance(km);
  return text ? <span className={cx(styles.distance, className)}>{text}</span> : null;
}

/** one_time: "Fri, 5 Dec · 6:30 PM" (Nepal time). always_on: the schedule label, e.g. "Daily, multiple slots". */
export function WhenLabel({ listing, className }) {
  if (listing.starts_at) {
    return (
      <time dateTime={listing.starts_at} className={cx(styles.when, className)}>
        {formatWhen(listing.starts_at)}
      </time>
    );
  }
  const summary = listing.schedule_summary;
  if (!summary?.label) return null;
  return (
    <span className={cx(styles.when, className)}>
      {summary.label}
      {summary.open_now && <span className={styles.open}> · Open now</span>}
    </span>
  );
}

/** How big it is: "Medium · 120 going" (one-time) or "42 booked this week" (always-on). */
export function SizeBadge({ listing, className }) {
  let text = null;
  if (listing.size_label) {
    text = listing.going > 0 ? `${listing.size_label} · ${formatCount(listing.going)} going` : listing.size_label;
  } else if (listing.popularity_label) {
    text = listing.popularity_label;
  }
  return text ? <span className={cx(styles.badge, className)}>{text}</span> : null;
}

/** "Few left" / "Sold out" (one-time listings only). */
export function AvailabilityBadge({ listing, className }) {
  if (listing.availability === "sold_out") return <span className={cx(styles.status, styles.soldOut, className)}>Sold out</span>;
  if (listing.availability === "few_left") return <span className={cx(styles.status, styles.fewLeft, className)}>Few left</span>;
  return null;
}
