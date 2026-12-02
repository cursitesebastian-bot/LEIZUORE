"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { listings } from "@/lib/api";
import { formatDistance, formatPriceFrom, formatWhen, kathmanduDate, weekdayKey } from "@/lib/format";
import { useLocation, locationParams } from "@/components/LocationContext";

import eventsStyles from "./EventsSection.module.css";
import trendingStyles from "./TrendingThisWeek.module.css";
import dineStyles from "./DineNearby.module.css";

const DAY_MS = 24 * 60 * 60 * 1000;
const filters = [
  { id: "week", label: "All week" },
  { id: "today", label: "Today" },
  { id: "tomorrow", label: "Tomorrow" },
  { id: "weekend", label: "Weekend" },
];

function listingHref(listing) {
  return `/${listing.category}/${listing.slug}`;
}

function imageStyle(url, variable) {
  return url ? { [variable]: `url(${JSON.stringify(url)})` } : undefined;
}

function place(listing) {
  return listing.is_online ? "Online" : [listing.venue_name, listing.area].filter(Boolean).join(", ");
}

function when(listing, now) {
  return listing.starts_at
    ? formatWhen(listing.starts_at, { now })
    : listing.schedule_summary?.label;
}

function matchesDay(listing, filter, now) {
  if (filter === "week") return true;
  if (!listing.starts_at) return false;
  if (filter === "weekend") return ["fri", "sat"].includes(weekdayKey(listing.starts_at));
  const date = filter === "tomorrow" ? new Date(now.getTime() + DAY_MS) : now;
  return kathmanduDate(listing.starts_at) === kathmanduDate(date);
}

function FeedMessage({ state, styles, onRetry, emptyText }) {
  if (state.status === "loading") {
    return (
      <div className={styles.loading} role="status" aria-label="Loading listings">
        {[1, 2, 3].map((item) => <span className={styles.skeleton} aria-hidden="true" key={item} />)}
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div className={styles.message} role="alert">
        <p>{state.error}</p>
        <button className={styles.retry} type="button" onClick={onRetry}>Try again</button>
      </div>
    );
  }
  if (!state.items.length) return <p className={styles.message}>{emptyText}</p>;
  return null;
}

function EventsRail({ state, location, openPicker, onRetry }) {
  const rail = useRef(null);
  const s = eventsStyles;
  const hasLocation = location?.lat != null && location?.lng != null;
  return (
    <section className={s.section} aria-labelledby="events-heading">
      <div className={s.sectionHeader}>
        <div>
          <h2 id="events-heading">Events &amp; activities</h2>
          <p className={s.scope}>
            {hasLocation ? location.label : "Showing everything. Choose your location to see what's near you."}
            {!hasLocation && (
              <> <button className={s.locationButton} type="button" onClick={openPicker}>Choose location</button></>
            )}
          </p>
        </div>
        {state.items.length > 1 && (
          <div className={s.railControls} aria-label="Event carousel controls">
            {[-1, 1].map((direction) => (
              <button
                className={s.railButton}
                type="button"
                key={direction}
                aria-label={direction < 0 ? "Scroll to earlier events" : "Scroll to later events"}
                aria-controls="events-rail"
                onClick={() => rail.current?.scrollBy({ left: direction * rail.current.clientWidth * 0.8, behavior: "smooth" })}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={direction < 0 ? "m15 18-6-6 6-6" : "m9 18 6-6-6-6"} /></svg>
              </button>
            ))}
          </div>
        )}
      </div>
      <FeedMessage state={state} styles={s} onRetry={onRetry} emptyText="No published listings here yet." />
      {state.status === "ready" && state.items.length > 0 && (
        <div ref={rail} className={s.eventRail} id="events-rail" role="region" aria-label="Events and activities">
          {state.items.map((item) => (
            <article className={s.eventCard} key={item.id}>
              <Link className={s.eventLink} href={listingHref(item)}>
                <div className={s.eventPoster} style={imageStyle(item.cover_image_url, "--event-image")} />
                <div className={s.eventDetails}>
                  <h3>{item.title}</h3>
                  {place(item) && <p className={s.venue}>{place(item)}</p>}
                  {when(item) && <span className={s.eventWhen}>{when(item)}</span>}
                  {formatDistance(item.distance_km) && <span className={s.eventWhen}>{formatDistance(item.distance_km)}</span>}
                  {formatPriceFrom(item) && <span className={s.eventWhen}>{formatPriceFrom(item)}</span>}
                </div>
              </Link>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function TrendingFacts({ item }) {
  const s = trendingStyles;
  const facts = [
    formatDistance(item.distance_km),
    item.size_label && (item.going > 0 ? `${item.size_label} · ${item.going} going` : item.size_label),
    item.popularity_label,
    formatPriceFrom(item),
  ].filter(Boolean);
  return facts.length > 0 && <span className={s.facts}>{facts.map((fact) => <span className={s.fact} key={fact}>{fact}</span>)}</span>;
}

function Trending({ state, location, onRetry }) {
  const [filter, setFilter] = useState("week");
  const s = trendingStyles;
  const available = filters.filter((f) => f.id === "week" || (state.now && state.items.some((item) => matchesDay(item, f.id, state.now))));
  const active = available.some((f) => f.id === filter) ? filter : "week";
  const [featured, ...rest] = state.now ? state.items.filter((item) => matchesDay(item, active, state.now)).slice(0, 5) : [];
  return (
    <section className={s.section} aria-labelledby="trending-title">
      <div className={s.inner}>
        <header className={s.header}>
          <div>
            <h2 className={s.heading} id="trending-title">Trending this week</h2>
            <p className={s.subheading}>{location?.label ? `${location.label} · next 7 days` : "Popular events and activities over the next 7 days."}</p>
          </div>
          {state.status === "ready" && available.length > 1 && (
            <div className={s.filters} role="group" aria-label="Filter by day">
              {available.map((f) => <button type="button" key={f.id} className={s.filter} aria-pressed={active === f.id} onClick={() => setFilter(f.id)}>{f.label}</button>)}
            </div>
          )}
        </header>
        <FeedMessage state={state} styles={s} onRetry={onRetry} emptyText="No upcoming listings found this week." />
        {state.status === "ready" && featured && (
          <>
            <div className={s.layout}>
              <Link className={s.featured} href={listingHref(featured)} style={imageStyle(featured.cover_image_url, "--event-image")}>
                <span className={s.featuredBody}>
                  <strong className={s.featuredTitle}>{featured.title}</strong>
                  {when(featured, state.now) && <span className={s.when}>{when(featured, state.now)}</span>}
                  {place(featured) && <span className={s.venue}>{place(featured)}</span>}
                  <TrendingFacts item={featured} />
                </span>
              </Link>
              {rest.length > 0 && <ol className={s.list}>{rest.map((item) => (
                <li key={item.id}>
                  <Link className={s.row} href={listingHref(item)}>
                    <span className={s.thumb} style={imageStyle(item.cover_image_url, "--event-image")} aria-hidden="true" />
                    <span className={s.rowBody}>
                      <strong className={s.rowTitle}>{item.title}</strong>
                      {when(item, state.now) && <span className={s.when}>{when(item, state.now)}</span>}
                      {place(item) && <span className={s.venue}>{place(item)}</span>}
                      <TrendingFacts item={item} />
                    </span>
                  </Link>
                </li>
              ))}</ol>}
            </div>
            <Link className={s.seeAll} href="/search">See all events</Link>
          </>
        )}
      </div>
    </section>
  );
}

function Dining({ state, location, onRetry }) {
  const s = dineStyles;
  if (state.status === "ready" && !state.items.length) return null;
  const hasLocation = location?.lat != null && location?.lng != null;
  return (
    <section className={s.section} aria-labelledby="dine-title">
      <div className={s.inner}>
        <header className={s.header}>
          <div>
            <h2 className={s.heading} id="dine-title">Dine nearby</h2>
            <p className={s.subheading}>{location?.label ? (hasLocation ? (location.label === "Near me" ? "Near you" : `Near ${location.label}`) : `In ${location.label}`) : "Discover places to eat across Nepal."}</p>
          </div>
          {state.items.length > 0 && <Link className={s.seeAll} href="/bites">See all places <span aria-hidden="true">→</span></Link>}
        </header>
        <FeedMessage state={state} styles={s} onRetry={onRetry} emptyText="" />
        {state.status === "ready" && state.items.length > 0 && (
          <div className={s.restaurantRail}>
            {state.items.map((item) => {
              const href = listingHref(item);
              const cuisine = item.highlights?.cuisines?.join(" · ");
              return (
                <article className={s.card} key={item.id}>
                  <Link className={s.cardLink} href={href} aria-label={`Open ${item.title}`}>
                    <div className={s.image} style={imageStyle(item.cover_image_url, "--restaurant-image")}>
                      {cuisine && <span className={s.cuisine}>{cuisine}</span>}
                    </div>
                  </Link>
                  <div className={s.cardBody}>
                    <div className={s.titleRow}>
                      <Link className={s.cardTitleLink} href={href}><h3>{item.title}</h3></Link>
                      {item.rating != null && <span className={s.rating}><b aria-hidden="true">★</b>{Number(item.rating).toFixed(1)}</span>}
                    </div>
                    {place(item) && <p className={s.venue}>{place(item)}</p>}
                    <div className={s.meta}>
                      {formatDistance(item.distance_km) && <span>{formatDistance(item.distance_km)}</span>}
                      {formatPriceFrom(item) && <span>{formatPriceFrom(item)}</span>}
                    </div>
                    {item.highlights?.offers?.[0] && <p className={s.offer}>{item.highlights.offers[0]}</p>}
                    <Link className={s.reserveButton} href={`${href}?book=table`}>
                      Reserve a table
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

export default function HomeListings({ variant }) {
  const { location, openPicker } = useLocation();
  const [state, setState] = useState({ status: "loading", items: [] });
  const [retry, setRetry] = useState(0);
  const diningArea = location && location.lat == null && location.lng == null
    ? (location.area || location.city || location.district || location.label?.split(",")[0].trim())
    : undefined;
  const query = JSON.stringify({
    ...locationParams(location),
    ...(variant === "dining" ? { category: "bites", kind: "always_on", sort: "trending", ...(diningArea ? { area: diningArea } : {}) } : {}),
    limit: variant === "events" ? 10 : variant === "dining" ? 4 : 6,
  });
  const requestKey = `${query}:${variant}:${retry}`;
  const current = state.key === requestKey ? state : { status: "loading", items: [] };
  useEffect(() => {
    const controller = new AbortController();
    const params = JSON.parse(query);
    const now = new Date();
    if (variant === "trending") {
      params.from = now.toISOString();
      params.to = new Date(now.getTime() + 7 * DAY_MS).toISOString();
    }
    listings.list(params, { signal: controller.signal })
      .then((result) => setState({ key: requestKey, status: "ready", items: result.items, now }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        setState({ key: requestKey, status: "error", error: error.message, items: [] });
      });
    return () => controller.abort();
  }, [query, requestKey, variant]);

  const onRetry = () => setRetry((count) => count + 1);
  if (variant === "events") return <EventsRail state={current} location={location} openPicker={openPicker} onRetry={onRetry} />;
  if (variant === "trending") return <Trending state={current} location={location} onRetry={onRetry} />;
  return <Dining state={current} location={location} onRetry={onRetry} />;
}
