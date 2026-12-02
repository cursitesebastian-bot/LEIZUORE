"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { listings, request } from "@/lib/api";
import { useLocation } from "@/components/LocationContext";
import { formatPriceFrom, formatWhen, kathmanduDate, kathmanduWeekend } from "@/lib/format";
import { sampleEvents } from "@/data/sampleEvents";
import { haversineKm } from "@/data/trending";
import styles from "./EventsDiscovery.module.css";

const TYPES = [
  { id: "music", label: "Music", icon: "♫" },
  { id: "comedy", label: "Comedy show", icon: "☺" },
  { id: "theatre", label: "Performances", icon: "✦" },
  { id: "film", label: "Screenings", icon: "▶" },
];
const PAGE_SIZE = 10;

function href(event) {
  return event.sample ? `/events/sample/${event.slug}` : `/${event.category}/${event.slug}`;
}

function matchesLocation(event, location) {
  if (!location) return true;
  if (location.label === "Near me" && Number.isFinite(location.lat) && Number.isFinite(location.lng)) {
    return Number.isFinite(event.lat) && Number.isFinite(event.lng) && haversineKm(location, event) <= 30;
  }
  const place = (location.area || location.city || location.district || location.label).toLowerCase();
  return [event.area, event.city, event.address, event.venue_name].some((value) => value?.toLowerCase().includes(place));
}

function isInDate(event, filter, now) {
  if (!filter) return true;
  if (!event.starts_at) return false;
  if (filter === "weekend") {
    const range = kathmanduWeekend(now);
    return event.starts_at >= new Date(range.from).toISOString() && event.starts_at < new Date(range.to).toISOString();
  }
  const day = filter === "tomorrow" ? new Date(now.getTime() + 86400000) : now;
  return kathmanduDate(event.starts_at) === kathmanduDate(day);
}

function posterStyle(event) {
  return event.cover_image_url ? { backgroundImage: `url(${JSON.stringify(event.cover_image_url)})` } : undefined;
}

function Card({ event }) {
  return (
    <article className={styles.card}>
      <Link href={href(event)} className={styles.cardLink}>
        <div className={styles.poster} style={posterStyle(event)}>
          {event.sample && <span className={styles.sampleBadge}>Sample</span>}
        </div>
        <p className={styles.date}>{formatWhen(event.starts_at) || "Date to be announced"}</p>
        <h3>{event.title}</h3>
        <div className={styles.cardMeta}>
          <span>{[event.venue_name, event.city || event.area].filter(Boolean).join(", ") || "Venue to be announced"}</span>
          <strong>{formatPriceFrom(event) || "Price TBA"}</strong>
        </div>
      </Link>
    </article>
  );
}

function Featured({ items, promoted, now }) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const current = items[index % items.length];
  useEffect(() => {
    if (paused || items.length < 2 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => setIndex((value) => (value + 1) % items.length), 6000);
    return () => window.clearInterval(timer);
  }, [items.length, paused]);
  if (!current) return null;
  const move = (delta) => setIndex((value) => (value + delta + items.length) % items.length);
  return (
    <section className={styles.featured} aria-label="Featured events" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setPaused(false); }}>
      <div className={styles.hero}>
        <div className={styles.heroBackdrop} style={posterStyle(current)} aria-hidden="true" />
        <div className={styles.heroContent}>
          <p className={styles.eyebrow}>{current.sample ? "Sample event" : promoted.has(current.id) && current.starts_at && new Date(current.starts_at) > now ? "Sponsored · test placement" : "Explore events"}</p>
          <p className={styles.heroDate}>{formatWhen(current.starts_at)}</p>
          <h2>{current.title}</h2>
          <p className={styles.heroVenue}>{[current.venue_name, current.city || current.area].filter(Boolean).join(", ")}</p>
          <p className={styles.heroPrice}>{formatPriceFrom(current) || "Price to be announced"}</p>
          <Link className={styles.whiteButton} href={href(current)}>{current.sample ? "View sample" : "Book tickets"} <span aria-hidden="true">→</span></Link>
        </div>
        <Link href={href(current)} className={styles.heroPoster} style={posterStyle(current)} aria-label={`View ${current.title}`} />
        {items.length > 1 && <div className={styles.arrows}>
          <button type="button" aria-label="Previous featured event" onClick={() => move(-1)}>←</button>
          <button type="button" aria-label="Next featured event" onClick={() => move(1)}>→</button>
        </div>}
      </div>
      {items.length > 1 && <div className={styles.dots} aria-label="Choose a featured event">
        {items.map((item, i) => <button key={item.id} type="button" aria-label={`Show featured event ${i + 1}`} aria-pressed={i === index % items.length} onClick={() => setIndex(i)} />)}
      </div>}
    </section>
  );
}

export default function EventsDiscovery({ currentTime }) {
  const { location, openPicker } = useLocation();
  const [now, setNow] = useState(() => new Date(currentTime));
  const [type, setType] = useState("");
  const [date, setDate] = useState("");
  const [visible, setVisible] = useState(PAGE_SIZE);
  const [state, setState] = useState({ status: "loading", items: [], cursors: {} });
  const [promoted, setPromoted] = useState(new Set());
  const [promotedEvents, setPromotedEvents] = useState([]);
  const [promotionError, setPromotionError] = useState("");
  const [retry, setRetry] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState("");
  const moreRequest = useRef(null);
  const locationName = location?.area || location?.city || location?.district || location?.label || "";
  const isGps = location?.label === "Near me" && Number.isFinite(location?.lat) && Number.isFinite(location?.lng);
  const dateQuery = date === "weekend"
    ? kathmanduWeekend(now)
    : date ? { date: kathmanduDate(date === "tomorrow" ? new Date(now.getTime() + 86400000) : now) } : {};
  const queryKey = JSON.stringify({
    ...(isGps ? { lat: location.lat, lng: location.lng } : locationName ? { area: locationName } : {}),
    ...dateQuery,
    ...(type ? { subtype: type } : {}),
  });

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const query = JSON.parse(queryKey);
    const categories = query.subtype ? ["shows"] : ["events", "shows"];
    Promise.all(categories.map((category) => listings.list({ category, ...query, limit: 50, sort: "trending" }, { signal: controller.signal })))
      .then((pages) => setState({ status: "ready", queryKey, items: pages.flatMap((page) => page.items), cursors: Object.fromEntries(categories.map((category, i) => [category, pages[i].next_cursor])) }))
      .catch((error) => { if (!controller.signal.aborted) setState({ status: "error", queryKey, error: error.message, items: [], cursors: {} }); });
    return () => { controller.abort(); moreRequest.current?.abort(); };
  }, [queryKey, retry]);

  useEffect(() => {
    if (process.env.NODE_ENV !== "development") return;
    const controller = new AbortController();
    request("/featured/test-placements", { signal: controller.signal })
      .then(async (result) => {
        const details = await Promise.all(result.items.map((item) => listings.detail(item.slug, { signal: controller.signal })));
        if (!controller.signal.aborted) {
          setPromoted(new Set(result.items.map((item) => item.id)));
          setPromotedEvents(details);
          setPromotionError("");
        }
      })
      .catch((error) => { if (!controller.signal.aborted) setPromotionError("Test featured placements are unavailable. " + error.message); });
    return () => controller.abort();
  }, [retry]);

  const samples = useMemo(() => now && process.env.NODE_ENV === "development" ? sampleEvents(now).filter((event) => matchesLocation(event, location)) : [], [now, location]);
  const all = useMemo(() => [...state.items, ...samples], [state.items, samples]);
  const filtered = useMemo(() => all.filter((event) => (!type || event.subtype === type) && (!now || isInDate(event, date, now))), [all, type, date, now]);
  const hero = useMemo(() => {
    const paid = promotedEvents.filter((event) => matchesLocation(event, location) && event.starts_at && new Date(event.starts_at) > now);
    const paidIds = new Set(paid.map((event) => event.id));
    const other = all.filter((event) => !paidIds.has(event.id)).slice(0, 5);
    const mixed = [];
    for (let i = 0; i < Math.max(paid.length, other.length); i++) {
      if (paid[i]) mixed.push(paid[i]);
      if (other[i]) mixed.push(other[i]);
    }
    return mixed;
  }, [all, promotedEvents, now, location]);

  function chooseType(value) { setType((old) => old === value ? "" : value); setVisible(PAGE_SIZE); }
  function chooseDate(value) { setDate((old) => old === value ? "" : value); setVisible(PAGE_SIZE); }

  async function loadMore() {
    if (loadingMore) return;
    setVisible((value) => value + PAGE_SIZE);
    if (!Object.values(state.cursors).some(Boolean)) return;
    const controller = new AbortController();
    moreRequest.current = controller;
    setLoadingMore(true);
    setMoreError("");
    try {
      const categories = ["events", "shows"].filter((category) => state.cursors[category]);
      const pages = await Promise.all(categories.map((category) => listings.list({ category, ...JSON.parse(queryKey), limit: 50, sort: "trending", cursor: state.cursors[category] }, { signal: controller.signal })));
      if (!controller.signal.aborted) setState((old) => ({ ...old, items: [...old.items, ...pages.flatMap((page) => page.items)], cursors: { ...old.cursors, ...Object.fromEntries(categories.map((category, i) => [category, pages[i].next_cursor])) } }));
    } catch (error) {
      if (!controller.signal.aborted) setMoreError(error.message);
    } finally { setLoadingMore(false); }
  }

  return (
    <div className={styles.page}>
      {(state.status === "loading" || state.queryKey !== queryKey) && <p className={styles.message} role="status">Loading events...</p>}
      {state.status === "error" && state.queryKey === queryKey && <div className={styles.message} role="alert"><p>Please wait a moment. {state.error}</p><button type="button" onClick={() => setRetry((value) => value + 1)}>Try again</button></div>}
      {state.status === "ready" && state.queryKey === queryKey && <>
        <Featured items={hero} promoted={promoted} now={now} />
        {promotionError && <p className={styles.message} role="alert">{promotionError}</p>}
        <section className={styles.explore} aria-labelledby="explore-events"><p className={styles.eyebrow}>Find your kind of fun</p><h2 id="explore-events">Explore events</h2><div className={styles.categories}>
          {TYPES.map((item) => <button type="button" key={item.id} aria-pressed={type === item.id} onClick={() => chooseType(item.id)}><span className={`${styles.categoryCircle} ${styles[item.id]}`} aria-hidden="true">{item.icon}</span><strong>{item.label}</strong></button>)}
        </div></section>
        <section aria-labelledby="all-events"><div className={styles.sectionHeader}><div><p className={styles.eyebrow}>Make plans</p><h2 id="all-events">All events</h2></div><p>{location ? location.label : "All locations"}</p></div>
          {samples.length > 0 && <p className={styles.sampleNote}>Sample events are fictional previews and cannot be booked.</p>}
          {filtered.length ? <div className={styles.grid}>{filtered.slice(0, visible).map((event) => <Card key={event.id} event={event} />)}</div> : <p className={styles.message}>Sorry, no events found{location ? ` in ${location.label}` : ""}. Try a different filter or location.</p>}
          <div className={styles.filters} aria-label="Event filters">
            <label>Filters <select aria-label="Event type" value={type} onChange={(e) => { setType(e.target.value); setVisible(PAGE_SIZE); }}><option value="">All types</option>{TYPES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}<option value="nightlife">Nightlife</option></select></label>
            {[["today", "Today"], ["tomorrow", "Tomorrow"], ["weekend", "This weekend"]].map(([value, label]) => <button key={value} type="button" aria-pressed={date === value} onClick={() => chooseDate(value)}>{label}</button>)}
            {[["music", "Music"], ["nightlife", "Nightlife"]].map(([value, label]) => <button key={value} type="button" aria-pressed={type === value} onClick={() => chooseType(value)}>{label}</button>)}
          </div>
          {type === "nightlife" && <p className={styles.sampleNote}>Nightlife is not yet a supported event type.</p>}
          {moreError && <p className={styles.message} role="alert">Couldn&apos;t load more events: {moreError}</p>}
          {(visible < filtered.length || Object.values(state.cursors).some(Boolean)) && <div className={styles.more}><button type="button" onClick={loadMore} disabled={loadingMore}>{loadingMore ? "Loading..." : "Load more"} <span aria-hidden="true">⌄</span></button></div>}
        </section>
      </>}
    </div>
  );
}
