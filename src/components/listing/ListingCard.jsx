import Link from "next/link";
import Button from "@/components/ui/Button";
import { cx } from "@/components/ui/cx";
import { PinIcon } from "@/components/ui/icons";
import { formatDistance, initialOf } from "@/lib/format";
import SaveButton from "./SaveButton";
import { AvailabilityBadge, PriceLabel, SizeBadge, WhenLabel } from "./labels";
import styles from "./ListingCard.module.css";

// Quiet dark tints for covers that have no photo. Deterministic (same title, same tint), never the brand gradient.
const TONES = [
  ["#1d1a24", "#0b0a10"],
  ["#182126", "#090d0f"],
  ["#241a1d", "#100a0c"],
  ["#1b2219", "#0a0d09"],
  ["#231f17", "#100d09"],
  ["#191c28", "#090a10"],
];

function toneFor(text) {
  let hash = 0;
  for (const character of text) hash = (hash * 31 + character.codePointAt(0)) >>> 0;
  return TONES[hash % TONES.length];
}

function Cover({ listing, ratio, priority, className }) {
  const [from, to] = toneFor(listing.title ?? listing.slug ?? "");
  return (
    <div className={cx(styles.cover, className)} style={{ "--ratio": ratio, "--tone-from": from, "--tone-to": to }}>
      <span className={styles.placeholder} aria-hidden="true">
        {initialOf(listing.title)}
      </span>
      {listing.cover_image_url && (
        // The API already resizes covers and re-encodes them to WebP, so next/image (and a remotePatterns
        // entry per environment) adds nothing here. The tinted placeholder above stays behind a failed load.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          className={styles.image}
          src={listing.cover_image_url}
          alt=""
          width={800}
          height={600}
          loading={priority ? "eager" : "lazy"}
          decoding="async"
        />
      )}
    </div>
  );
}

function Place({ listing }) {
  const where = listing.is_online ? "Online" : [listing.venue_name, listing.area].filter(Boolean).join(", ");
  const distance = formatDistance(listing.distance_km);
  if (!where && !distance) return null;
  return (
    <p className={styles.place}>
      <PinIcon size={14} className={styles.pin} />
      {where && <span className={styles.placeText}>{where}</span>}
      {distance && <span className={styles.distance}>{distance}</span>}
    </p>
  );
}

function When({ listing }) {
  if (!listing.starts_at && !listing.schedule_summary?.label) return null;
  return (
    <p className={styles.when}>
      <WhenLabel listing={listing} />
    </p>
  );
}

function Rating({ listing }) {
  // Only real reviews count: until the API sends a rating there is nothing to show.
  return listing.rating === null || listing.rating === undefined ? null : (
    <span className={styles.rating}>
      <span aria-hidden="true">★</span> {Number(listing.rating).toFixed(1)}
      <span className="z-sr-only"> out of 5</span>
    </span>
  );
}

function Facts({ listing }) {
  return (
    <div className={styles.facts}>
      <PriceLabel listing={listing} />
      <SizeBadge listing={listing} />
      <Rating listing={listing} />
    </div>
  );
}

function PriceRange({ value }) {
  const level = Math.min(Math.max(Number(value) || 0, 0), 4);
  if (!level) return null;
  return (
    <span className={styles.range} role="img" aria-label={`Price range ${level} of 4`}>
      {[1, 2, 3, 4].map((step) => (
        <span key={step} className={step <= level ? styles.rangeOn : styles.rangeOff} aria-hidden="true">
          Rs
        </span>
      ))}
    </span>
  );
}

function Title({ listing, href, as: Heading, className }) {
  return (
    <Heading className={cx(styles.title, className)}>
      <Link href={href} className={styles.link}>
        {listing.title}
      </Link>
    </Heading>
  );
}

/** The card look each category uses: shows are posters, bites are places, the rest the standard card. */
export function variantForCategory(category) {
  return category === "shows" ? "poster" : category === "bites" ? "place" : "standard";
}

/**
 * One listing, four looks. `listing` is the API's ListingCard.
 *
 *   <ListingCard listing={item} />                      standard: 4:3 image on top (events, activities, fitness)
 *   <ListingCard listing={item} variant="poster" />     2:3 poster, text over the image (shows)
 *   <ListingCard listing={item} variant="place" />      cuisine, price range, offer, "Book a table" (bites)
 *   <ListingCard listing={item} variant="row" />        compact row for lists, search and schedules
 *
 * Props: variant, priority (first row of images: load eagerly), showSave (default true), headingLevel ("h3"),
 * className. The whole card links to `/${category}/${slug}`; image, title, when, place, distance (only with a
 * location), price from, size or popularity hint and rating (only when the API has one) come from the data.
 * Render it in a grid whose cells let it stretch (the card fills its cell height).
 */
export default function ListingCard({
  listing,
  variant = "standard",
  priority = false,
  showSave = true,
  headingLevel = "h3",
  discovery = false,
  destination = false,
  className,
  href: customHref,
}) {
  const href = customHref ?? `/${listing.category}/${listing.slug}`;
  const heading = { as: headingLevel };

  if (variant === "poster") {
    return (
      <article className={cx(styles.card, styles.poster, discovery && styles.discovery, className)}>
        <Cover listing={listing} ratio="2 / 3" priority={priority} className={styles.posterCover} />
        <div className={styles.posterShade} aria-hidden="true" />
        <div className={styles.posterTop}>
          <AvailabilityBadge listing={listing} />
          {showSave && <SaveButton listingId={listing.id} title={listing.title} className={styles.posterSave} />}
        </div>
        <div className={styles.posterBody}>
          <Title listing={listing} href={href} {...heading} className={styles.posterTitle} />
          <When listing={listing} />
          <Place listing={listing} />
          <Facts listing={listing} />
        </div>
      </article>
    );
  }

  if (variant === "row") {
    return (
      <article className={cx(styles.card, styles.row, discovery && styles.discovery, className)}>
        <Cover listing={listing} ratio="1 / 1" priority={priority} className={styles.rowThumb} />
        <div className={styles.rowBody}>
          <Title listing={listing} href={href} {...heading} className={styles.rowTitle} />
          <When listing={listing} />
          <Place listing={listing} />
          <PriceLabel listing={listing} className={styles.rowPrice} />
        </div>
        {showSave && <SaveButton listingId={listing.id} title={listing.title} className={styles.rowSave} />}
      </article>
    );
  }

  const isPlace = variant === "place";
  const cuisines = listing.highlights?.cuisines ?? [];
  const offer = listing.highlights?.offers?.[0];
  const summary = listing.schedule_summary;

  return (
    <article className={cx(styles.card, isPlace ? styles.placeCard : styles.standard, discovery && styles.discovery, destination && styles.destination, className)}>
      <div className={styles.media}>
        <Cover listing={listing} ratio={isPlace ? "16 / 10" : "4 / 3"} priority={priority} />
        <div className={styles.badges}>
          <AvailabilityBadge listing={listing} />
        </div>
        {showSave && <SaveButton listingId={listing.id} title={listing.title} className={styles.save} />}
      </div>
      <div className={styles.body}>
        {destination && !isPlace && <When listing={listing} />}
        <Title listing={listing} href={href} {...heading} />
        {isPlace ? (
          <>
            {(cuisines.length > 0 || listing.highlights?.price_range) && (
              <p className={styles.cuisine}>
                {cuisines.length > 0 && <span>{cuisines.slice(0, 3).join(" · ")}</span>}
                <PriceRange value={listing.highlights?.price_range} />
              </p>
            )}
            <Place listing={listing} />
            {offer && <p className={styles.offer}>{offer}</p>}
            <div className={styles.placeFooter}>
              {summary?.open_now !== undefined && summary?.open_now !== null && (
                <span className={summary.open_now ? styles.openNow : styles.closedNow}>
                  {summary.open_now ? "Open now" : "Closed now"}
                  {summary.hours_today ? ` · ${summary.hours_today}` : ""}
                </span>
              )}
              <Button href={`${href}?book=table`} variant="secondary" size="sm" className={styles.book}>
                Book a table
              </Button>
            </div>
          </>
        ) : (
          <>
            {!destination && <When listing={listing} />}
            <Place listing={listing} />
            <Facts listing={listing} />
          </>
        )}
      </div>
    </article>
  );
}
