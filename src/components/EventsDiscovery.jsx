"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { listings, request } from "@/lib/api";
import { useLocation } from "@/components/LocationContext";
import {
  formatPriceFrom,
  formatWhen,
  kathmanduDate,
  kathmanduWeekend,
} from "@/lib/format";
import { sampleEvents } from "@/data/sampleEvents";
import { sampleActivities } from "@/data/sampleActivities";
import { sampleFitness } from "@/data/sampleFitness";
import { haversineKm } from "@/data/trending";
import ListingCard from "@/components/listing/ListingCard";
import PosterVideo, { videoOf } from "@/components/PosterVideo";
import dining from "./Discovery.module.css";
import styles from "./EventsDiscovery.module.css";
import waveStyles from "./WaveBand.module.css";

const has = (list, ...words) =>
  Array.isArray(list) &&
  list.some((item) => words.some((word) => item?.toLowerCase().includes(word)));
const cuisinesOf = (event) => event.highlights?.cuisines;
const styleOf = (event) => event.highlights?.dining_style;
const seatsOf = (event) => event.highlights?.seats ?? 0;
const PRICE_BANDS = ["Budget", "Moderate", "Upscale", "Fine dining"];

const TYPES = [
  { id: "music", label: "Music", icon: "♫" },
  { id: "comedy", label: "Comedy show", icon: "☺" },
  { id: "theatre", label: "Performances", icon: "✦" },
  { id: "charity", label: "charity", icon: "F" },
];
const DATE_FILTERS = [
  ["today", "Today"],
  ["tomorrow", "Tomorrow"],
  ["weekend", "This weekend"],
];


const VARIANTS = {
  events: {
    noun: "events",
    upcoming: true,
    categories: ["events", "shows"],
    subtypeCategories: ["shows"],
    types: TYPES,
    extraTypes: [["nightlife", "Nightlife"]],
    chips: [
      ["music", "Music"],
      ["nightlife", "Nightlife"],
    ],
    samples: (now) => sampleEvents(now),
    samplePath: "/events/sample",
    eyebrow: "Explore events",
    cta: "Book tickets",
    exploreTitle: "Explore events",
    allTitle: "All events",
    serverDates: true,
  },
  activities: {
    noun: "activities",
    categories: ["activities"],
    subtypeCategories: ["activities"],
    types: [
      { id: "gaming", label: "Game zones", icon: "◉", tone: "music" },
      { id: "bowling_sports", label: "Bowling", icon: "●", tone: "comedy" },
      { id: "adventure", label: "Adventure", icon: "▲", tone: "theatre" },
      { id: "workshop_class", label: "Workshops", icon: "✎", tone: "charity" },
    ],
    extraTypes: [
      ["kids_play", "Kids play"],
      ["vr", "VR"],
      ["escape_room", "Escape rooms"],
      ["karting", "Karting"],
    ],
    chips: [
      ["bowling_sports", "Bowling"],
      ["gaming", "Arcades"],
    ],
    samples: () => sampleActivities(),
    samplePath: "/activities/sample",
    eyebrow: "Explore activities",
    cta: "Book now",
    exploreTitle: "Explore activities",
    allTitle: "All activities",
    serverDates: false,
    nearTitle: "Bowling alleys near you",
    nearType: "bowling_sports",
    trendingTitle: "Trending activities",
  },
  fitness: {
    noun: "fitness listings",
    categories: ["fitness"],
    subtypeCategories: ["fitness"],
    types: [
      { id: "run", label: "Running", icon: "➜", subtype: "run_club", tone: "music" },
      { id: "gym", label: "Gyms & studios", icon: "◆", subtype: "gym_studio", tone: "comedy" },
      { id: "futsal", label: "Futsal", icon: "●", subtype: "team_sports", match: /futsal|football/i, tone: "theatre" },
      { id: "yoga", label: "Yoga & meditation", icon: "☯", subtype: "yoga", tone: "charity" },
      { id: "zumba", label: "Zumba", icon: "♪", subtype: "class", match: /zumba|dance/i, tone: "comedy" },
      { id: "pilates", label: "Pilates", icon: "∞", subtype: "class", match: /pilates/i, tone: "music" },
      { id: "tennis", label: "Tennis", icon: "◍", subtype: "team_sports", match: /tennis|squash|pickleball/i, tone: "charity" },
      { id: "basketball", label: "Basketball", icon: "◉", subtype: "team_sports", match: /basketball/i, tone: "theatre" },
      { id: "badminton", label: "Badminton", icon: "↗", subtype: "team_sports", match: /badminton/i, tone: "music" },
      { id: "cricket", label: "Cricket", icon: "▮", subtype: "team_sports", match: /cricket/i, tone: "comedy" },
      { id: "climbing", label: "Climbing", icon: "▲", subtype: "climbing", tone: "theatre" },
      { id: "martial", label: "Martial arts", icon: "✦", subtype: "class", match: /boxing|karate|taekwondo|martial|mma/i, tone: "charity" },
      { id: "crossfit", label: "CrossFit", icon: "✚", subtype: "gym_studio", match: /crossfit|hiit|strength/i, tone: "music" },
      { id: "swimming", label: "Swimming", icon: "≈", subtype: "class", match: /swim/i, tone: "comedy" },
      { id: "cycling", label: "Cycling", icon: "◎", subtype: "run_club", match: /cycl|ride/i, tone: "theatre" },
      { id: "hiking", label: "Hiking", icon: "⌂", subtype: "run_club", match: /hik|trek|trail/i, tone: "charity" },
    ],
    extraTypes: [],
    chips: [
      ["run", "Running"],
      ["gym", "Gyms"],
    ],
    samples: () => sampleFitness(),
    samplePath: "/fitness/sample",
    eyebrow: "Explore fitness",
    cta: "Book now",
    exploreTitle: "Explore fitness",
    allTitle: "Lock in",
    serverDates: false,
    nearTitle: "Run clubs near you",
    nearType: "run",
    trendingTitle: "Trending in fitness",
  },
  shows: {
    noun: "shows",
    categories: ["shows"],
    subtypeCategories: ["shows"],
    types: [
      { id: "movies", label: "Movies", icon: "▶", subtype: "film", tone: "music" },
      { id: "theatre", label: "Theatre", icon: "✦", subtype: "theatre", tone: "theatre" },
      { id: "comedy", label: "Comedy shows", icon: "☺", subtype: "comedy", tone: "comedy" },
      { id: "standup", label: "Stand-up & open mic", icon: "🎤", subtype: "comedy", match: /stand-?up|open mic|laugh/i, tone: "charity" },
      { id: "music", label: "Live music", icon: "♫", subtype: "music", tone: "charity" },
      { id: "festival", label: "Festivals", icon: "★", subtype: "festival", tone: "music" },
    ],
    extraTypes: [],
    chips: [
      ["movies", "Movies"],
      ["comedy", "Comedy"],
    ],
    samples: (now) => sampleEvents(now),
    samplePath: "/shows/sample",
    eyebrow: "Now showing",
    cta: "Book tickets",
    exploreTitle: "Explore shows",
    allTitle: "All shows",
    serverDates: true,
    trendingTitle: "Trending shows",
    sections: [
      {
        id: "week",
        title: "Shows this week",
        test: (event, now) =>
          event.starts_at &&
          new Date(event.starts_at) >= now &&
          new Date(event.starts_at) < new Date(now.getTime() + 7 * 86400000),
      },
      {
        id: "budget",
        title: "Under NPR 1,000",
        test: (event, now) =>
          event.starts_at &&
          new Date(event.starts_at) >= now &&
          (event.is_free || (event.price_from_npr ?? Infinity) <= 1000),
      },
    ],
  },
  bites: {
    noun: "restaurants",
    bandRows: true,
    categories: ["bites"],
    subtypeCategories: ["bites"],
    places: true,
    noDates: true,
    types: [
      { id: "restaurant", label: "Restaurants", icon: "🍽", subtype: "restaurant", tone: "music" },
      { id: "cafe", label: "Cafes & bakeries", icon: "☕", subtype: "cafe", tone: "comedy" },
      { id: "bar", label: "Bars & lounges", icon: "🍸", subtype: "bar", tone: "theatre" },
      { id: "nepali", label: "Nepali & Newari", icon: "🥘", test: (e) => has(cuisinesOf(e), "nepali", "newari"), tone: "charity" },
      { id: "momo", label: "Momos & Tibetan", icon: "🥟", test: (e) => has(cuisinesOf(e), "momo", "tibetan"), tone: "music" },
      { id: "continental", label: "Continental & Asian", icon: "🍝", test: (e) => has(cuisinesOf(e), "continental", "asian"), tone: "comedy" },
      { id: "indian", label: "Indian", icon: "🍛", test: (e) => has(cuisinesOf(e), "indian"), tone: "theatre" },
    ],
    extraTypes: [],
    chips: [
      ["bar", "Bars"],
      ["restaurant", "Dining"],
      ["cafe", "Cafes"],
    ],
    flags: [
      ["offers", "Offers", (e) => (e.highlights?.offers?.length ?? 0) > 0],
      ["seats50", "Seats 50+", (e) => seatsOf(e) >= 50],
      ["seats80", "Seats 80+", (e) => seatsOf(e) >= 80],
    ],
    samples: () => [],
    samplePath: "/bites/sample",
    eyebrow: "Eat out",
    cta: "Book a table",
    exploreTitle: "Explore restaurants",
    allTitle: "All restaurants",
    serverDates: false,
    subline: (event) =>
      event.highlights?.offers?.[0]
        ? `Offer: ${event.highlights.offers[0]}`
        : (cuisinesOf(event) ?? []).join(" · "),
    priceLabel: (event) => {
      const n = event.highlights?.price_range;
      return n ? `${"Rs ".repeat(n).trim()} · ${PRICE_BANDS[n - 1]}` : "Table booking";
    },
    sections: [
      {
        id: "pubs",
        title: "Pubs & bars",
        places: true,
        test: (event) => event.subtype === "bar" || has(styleOf(event), "pub"),
      },
      {
        id: "family",
        title: "Family dining",
        places: true,
        test: (event) => has(styleOf(event), "family"),
      },
    ],
  },
};

function matchesType(v, event, id) {
  const def = v.types.find((t) => t.id === id);
  if (!def) return !id || event.subtype === id;
  if (def.test) return def.test(event);
  return (
    event.subtype === (def.subtype ?? def.id) &&
    (!def.match || def.match.test(event.title))
  );
}

function href(event, variant) {
  return event.sample
    ? `${variant.samplePath}/${event.slug}`
    : `/${event.category}/${event.slug}`;
}

function matchesLocation(event, location) {
  if (!location) return true;
  if (
    location.label === "Near me" &&
    Number.isFinite(location.lat) &&
    Number.isFinite(location.lng)
  ) {
    return (
      Number.isFinite(event.lat) &&
      Number.isFinite(event.lng) &&
      haversineKm(location, event) <= 30
    );
  }
  const place = (
    location.area ||
    location.city ||
    location.district ||
    location.label
  ).toLowerCase();
  return [event.area, event.city, event.address, event.venue_name].some(
    (value) => value?.toLowerCase().includes(place),
  );
}

function isInDate(event, filter, now) {
  if (!filter) return true;
  if (!event.starts_at) return event.category !== "events" && event.category !== "shows";
  if (filter === "weekend") {
    const range = kathmanduWeekend(now);
    return (
      event.starts_at >= new Date(range.from).toISOString() &&
      event.starts_at < new Date(range.to).toISOString()
    );
  }
  const day = filter === "tomorrow" ? new Date(now.getTime() + 86400000) : now;
  return kathmanduDate(event.starts_at) === kathmanduDate(day);
}

function posterStyle(event) {
  return event.cover_image_url
    ? { backgroundImage: `url(${JSON.stringify(event.cover_image_url)})` }
    : undefined;
}

function Card({ event, variant }) {
  return (
    <article className={styles.card}>
      <Link href={href(event, variant)} className={styles.cardLink}>
        <div className={styles.poster} style={posterStyle(event)}>
          <PosterVideo src={videoOf(event)} poster={event.cover_image_url} />
        </div>
        <p className={styles.date}>
          {variant.subline?.(event) ||
            formatWhen(event.starts_at) ||
            (event.category !== "events" && event.category !== "shows"
              ? "Flexible timing"
              : "Date to be announced")}
        </p>
        <h3>{event.title}</h3>
        <div className={styles.cardMeta}>
          <span>
            {[event.venue_name, event.city || event.area]
              .filter(Boolean)
              .join(", ") || "Venue to be announced"}
          </span>
          <strong>
            {variant.priceLabel?.(event) || formatPriceFrom(event) || "Price TBA"}
          </strong>
        </div>
      </Link>
    </article>
  );
}

function PlaceGrid({ items }) {
  return (
    <div className={dining.grid}>
      {items.map((listing) => (
        <ListingCard
          key={listing.id}
          listing={listing}
          variant="place"
          discovery
          destination
        />
      ))}
    </div>
  );
}

function HeroSlide({ event, promoted, now, variant }) {
  return (
    <>
      <div
        className={styles.heroBackdrop}
        style={posterStyle(event)}
        aria-hidden="true"
      />
      <div className={styles.heroContent}>
        <p className={styles.eyebrow}>
          {event.sample
            ? "Preview listing"
            : promoted.has(event.id) &&
                event.starts_at &&
                new Date(event.starts_at) > now
              ? "Sponsored · test placement"
              : variant.eyebrow}
        </p>
        {event.starts_at && (
          <p className={styles.heroDate}>{formatWhen(event.starts_at)}</p>
        )}
        <h2>{event.title}</h2>
        <p className={styles.heroVenue}>
          {[event.venue_name, event.city || event.area]
            .filter(Boolean)
            .join(", ")}
        </p>
        <p className={styles.heroPrice}>
          {variant.priceLabel?.(event) ||
            formatPriceFrom(event) ||
            "Price to be announced"}
        </p>
        <Link className={styles.whiteButton} href={href(event, variant)}>
          {event.sample ? "View sample" : variant.cta}{" "}
          <span aria-hidden="true">→</span>
        </Link>
      </div>
      <Link
        href={href(event, variant)}
        className={styles.heroPoster}
        style={posterStyle(event)}
        aria-label={`View ${event.title}`}
      >
        <PosterVideo src={videoOf(event)} poster={event.cover_image_url} />
      </Link>
    </>
  );
}

function CardRow({ items, variant }) {
  const ref = useRef(null);
  const [pages, setPages] = useState(1);
  const [page, setPage] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const count = Math.max(
        1,
        Math.ceil((el.scrollWidth - 2) / el.clientWidth),
      );
      setPages(count);
      const max = el.scrollWidth - el.clientWidth;
      setPage(
        max <= 0
          ? 0
          : Math.round((el.scrollLeft / max) * (count - 1)),
      );
    };
    measure();
    el.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    return () => {
      el.removeEventListener("scroll", measure);
      window.removeEventListener("resize", measure);
    };
  }, [items.length]);
  function go(target) {
    const el = ref.current;
    const max = el.scrollWidth - el.clientWidth;
    const index = Math.min(Math.max(target, 0), pages - 1);
    el.scrollTo({
      left: pages > 1 ? (max * index) / (pages - 1) : 0,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth",
    });
  }
  return (
    <div>
      <div className={styles.nearRow} ref={ref}>
        {items.map((event) => (
          <Card key={event.id} event={event} variant={variant} />
        ))}
      </div>
      {pages > 1 && (
        <div className={styles.rowControls}>
          <button
            type="button"
            aria-label="Previous"
            disabled={page === 0}
            onClick={() => go(page - 1)}
          >
            ←
          </button>
          <div className={styles.dots}>
            {Array.from({ length: pages }, (_, i) => (
              <button
                key={i}
                type="button"
                aria-label={`Go to page ${i + 1}`}
                aria-pressed={i === page}
                onClick={() => go(i)}
              />
            ))}
          </div>
          <button
            type="button"
            aria-label="Next"
            disabled={page === pages - 1}
            onClick={() => go(page + 1)}
          >
            →
          </button>
        </div>
      )}
    </div>
  );
}

function Featured({ items, promoted, now, slide, setSlide, variant }) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const current = items[slide.index % items.length];
  function navigate(target, direction) {
    setSlide((old) => {
      const currentIndex = old.index % items.length;
      const nextIndex = (target(currentIndex) + items.length) % items.length;
      if (nextIndex === currentIndex) return old;
      return {
        index: nextIndex,
        previous: items[currentIndex],
        direction,
        sequence: old.sequence + 1,
      };
    });
  }
  useEffect(() => {
    if (hovered || focused || items.length < 2) return;
    const timer = window.setInterval(() => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      setSlide((old) => ({
        index: (old.index + 1) % items.length,
        previous: items[old.index % items.length],
        direction: 1,
        sequence: old.sequence + 1,
      }));
    }, 6000);
    return () => window.clearInterval(timer);
  }, [items, hovered, focused, setSlide]);
  useEffect(() => {
    if (!slide.previous) return;
    const timer = window.setTimeout(
      () => setSlide((old) => ({ ...old, previous: null })),
      700,
    );
    return () => window.clearTimeout(timer);
  }, [slide.previous, slide.sequence, setSlide]);
  if (!current) return null;
  return (
    <section
      className={styles.featured}
      aria-label={`Featured ${variant.noun}`}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setFocused(false);
      }}
    >
      <div className={styles.hero}>
        {slide.previous && (
          <div
            className={`${styles.heroSlide} ${styles.outgoing} ${slide.direction > 0 ? styles.exitLeft : styles.exitRight}`}
            aria-hidden="true"
            inert
          >
            <HeroSlide
              event={slide.previous}
              promoted={promoted}
              now={now}
              variant={variant}
            />
          </div>
        )}
        <div
          key={slide.sequence}
          className={`${styles.heroSlide} ${slide.previous ? (slide.direction > 0 ? styles.enterRight : styles.enterLeft) : ""}`}
        >
          <HeroSlide
            event={current}
            promoted={promoted}
            now={now}
            variant={variant}
          />
        </div>
        {items.length > 1 && (
          <div className={styles.arrows}>
            <button
              type="button"
              aria-label="Previous featured event"
              onClick={() => navigate((index) => index - 1, -1)}
            >
              ←
            </button>
            <button
              type="button"
              aria-label="Next featured event"
              onClick={() => navigate((index) => index + 1, 1)}
            >
              →
            </button>
          </div>
        )}
      </div>
      {items.length > 1 && (
        <div className={styles.dots} aria-label="Choose a featured event">
          {items.map((item, i) => (
            <button
              key={item.id}
              type="button"
              aria-label={`Show featured event ${i + 1}`}
              aria-pressed={i === slide.index % items.length}
              onClick={() =>
                navigate(() => i, i >= slide.index % items.length ? 1 : -1)
              }
            />
          ))}
        </div>
      )}
    </section>
  );
}

export default function EventsDiscovery({ currentTime, variant = "events" }) {
  const v = VARIANTS[variant];
  const { location, openPicker } = useLocation();
  const [now, setNow] = useState(() => new Date(currentTime));
  const [type, setType] = useState("");
  const [date, setDate] = useState("");
  const [flags, setFlags] = useState([]);
  const [slide, setSlide] = useState({
    index: 0,
    previous: null,
    direction: 1,
    sequence: 0,
  });
  const [state, setState] = useState({
    status: "loading",
    items: [],
  });
  const [promoted, setPromoted] = useState(new Set());
  const [promotedEvents, setPromotedEvents] = useState([]);
  const [promotionError, setPromotionError] = useState("");
  const [retry, setRetry] = useState(0);
  const locationName =
    location?.area ||
    location?.city ||
    location?.district ||
    location?.label ||
    "";
  const isGps =
    location?.label === "Near me" &&
    Number.isFinite(location?.lat) &&
    Number.isFinite(location?.lng);
  const dateQuery = !v.serverDates
    ? {}
    : date === "weekend"
      ? kathmanduWeekend(now)
      : date
        ? {
            date: kathmanduDate(
              date === "tomorrow" ? new Date(now.getTime() + 86400000) : now,
            ),
          }
        : {};
  const queryKey = JSON.stringify({
    ...(isGps
      ? { lat: location.lat, lng: location.lng }
      : locationName
        ? { area: locationName }
        : {}),
    ...dateQuery,
    ...(type
      ? (() => {
          const def = v.types.find((t) => t.id === type);
          const subtype = def
            ? (def.subtype ?? (def.test ? undefined : def.id))
            : type;
          return subtype ? { subtype } : {};
        })()
      : {}),
  });

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const query = JSON.parse(queryKey);
    const categories = query.subtype ? v.subtypeCategories : v.categories;
    Promise.all(
      categories.map(async (category) => {
        const items = [];
        let cursor;
        for (let page = 0; page < 20; page++) {
          const result = await listings.list(
            {
              category,
              ...query,
              limit: 50,
              sort: "trending",
              ...(cursor ? { cursor } : {}),
            },
            { signal: controller.signal },
          );
          items.push(...result.items);
          cursor = result.next_cursor;
          if (!cursor) break;
        }
        return items;
      }),
    )
      .then((pages) =>
        setState({
          status: "ready",
          queryKey,
          items: pages.flat(),
        }),
      )
      .catch((error) => {
        if (!controller.signal.aborted)
          setState({
            status: "error",
            queryKey,
            error: error.message,
            items: [],
          });
      });
    return () => {
      controller.abort();
    };
  }, [queryKey, retry, v]);

  useEffect(() => {
    if (process.env.NODE_ENV !== "development" || variant !== "events") return;
    const controller = new AbortController();
    request("/featured/test-placements", { signal: controller.signal })
      .then(async (result) => {
        const details = await Promise.all(
          result.items.map((item) =>
            listings.detail(item.slug, { signal: controller.signal }),
          ),
        );
        if (!controller.signal.aborted) {
          setPromoted(new Set(result.items.map((item) => item.id)));
          setPromotedEvents(details);
          setPromotionError("");
        }
      })
      .catch((error) => {
        if (!controller.signal.aborted)
          setPromotionError(
            "Test featured placements are unavailable. " + error.message,
          );
      });
    return () => controller.abort();
  }, [retry, variant]);

  const samples = useMemo(
    () =>
      now && process.env.NODE_ENV === "development"
        ? v.samples(now).filter((event) => matchesLocation(event, location))
        : [],
    [now, location, v],
  );
  const all = useMemo(
    () => [...state.items, ...samples],
    [state.items, samples],
  );
  const filtered = useMemo(
    () =>
      all.filter(
        (event) =>
          (!type || matchesType(v, event, type)) &&
          flags.every((id) =>
            v.flags.find(([key]) => key === id)?.[2](event),
          ) &&
          (!now || isInDate(event, date, now)),
      ),
    [all, type, date, flags, now, v],
  );
  const sections = useMemo(
    () =>
      (v.sections ?? [])
        .map((section) => ({
          ...section,
          items: filtered.filter((event) => section.test(event, now)),
        }))
        .filter((section) => section.items.length > 0),
    [filtered, now, v],
  );
  const hero = useMemo(() => {
    const paid = promotedEvents.filter(
      (event) =>
        matchesLocation(event, location) &&
        event.starts_at &&
        new Date(event.starts_at) > now,
    );
    const paidIds = new Set(paid.map((event) => event.id));
    const other = all.filter((event) => !paidIds.has(event.id)).slice(0, 5);
    const mixed = [];
    for (let i = 0; i < Math.max(paid.length, other.length); i++) {
      if (paid[i]) mixed.push(paid[i]);
      if (other[i]) mixed.push(other[i]);
    }
    return mixed;
  }, [all, promotedEvents, now, location]);
  const glowEvent =
    state.status === "ready" && state.queryKey === queryKey
      ? hero[slide.index % hero.length]
      : null;

  const nearType = type || v.nearType;
  const nearRow = v.nearType
    ? filtered.filter((event) => !nearType || matchesType(v, event, nearType))
    : [];
  const nearTitle = type
    ? `${v.types.find((t) => t.id === type)?.label ?? "Popular"} near you`
    : v.nearTitle;

  const upcoming = useMemo(() => {
    if (!v.upcoming || !now) return [];
    const from = kathmanduDate(new Date(now.getTime() + 86400000));
    const to = kathmanduDate(new Date(now.getTime() + 7 * 86400000));
    return filtered
      .filter((event) => {
        if (!event.starts_at) return false;
        const day = kathmanduDate(event.starts_at);
        return day >= from && day <= to;
      })
      .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  }, [filtered, now, v]);

  const rows = (
    <>
      {v.trendingTitle && filtered.length >= 3 && (
        <section aria-labelledby="trending">
          <div className={styles.sectionHeader}>
            <h2 id="trending">{v.trendingTitle}</h2>
          </div>
          <CardRow items={filtered.slice(0, 10)} variant={v} />
        </section>
      )}
      {nearRow.length >= 3 && (
        <section aria-labelledby="near-you">
          <div className={styles.sectionHeader}>
            <h2 id="near-you">{nearTitle}</h2>
          </div>
          <CardRow items={nearRow} variant={v} />
        </section>
      )}
      {sections.map((section) => (
        <section key={section.id} aria-labelledby={`section-${section.id}`}>
          <div className={styles.sectionHeader}>
            <h2 id={`section-${section.id}`}>{section.title}</h2>
          </div>
          {section.places ? (
            <PlaceGrid items={section.items} />
          ) : (
            <CardRow items={section.items} variant={v} />
          )}
        </section>
      ))}
    </>
  );

  function chooseType(value) {
    setType((old) => (old === value ? "" : value));
  }
  function chooseDate(value) {
    setDate((old) => (old === value ? "" : value));
  }
  function chooseFlag(value) {
    setFlags((old) =>
      old.includes(value) ? old.filter((id) => id !== value) : [...old, value],
    );
  }

  return (
    <div className={styles.page}>
      {glowEvent && (
        <div className={styles.glowLayer} aria-hidden="true">
          {slide.previous && (
            <div
              className={`${styles.pageGlow} ${styles.glowOut}`}
              style={posterStyle(slide.previous)}
            />
          )}
          <div
            key={slide.sequence}
            className={`${styles.pageGlow} ${slide.previous ? styles.glowIn : ""}`}
            style={posterStyle(glowEvent)}
          />
        </div>
      )}
      {(state.status === "loading" || state.queryKey !== queryKey) && (
        <p className={styles.message} role="status">
          Loading {v.noun}...
        </p>
      )}
      {state.status === "error" && state.queryKey === queryKey && (
        <div className={styles.message} role="alert">
          <p>Please wait a moment. {state.error}</p>
          <button type="button" onClick={() => setRetry((value) => value + 1)}>
            Try again
          </button>
        </div>
      )}
      {state.status === "ready" && state.queryKey === queryKey && (
        <>
          <Featured
            items={hero}
            promoted={promoted}
            now={now}
            slide={slide}
            setSlide={setSlide}
            variant={v}
          />
          {promotionError && (
            <p className={styles.message} role="alert">
              {promotionError}
            </p>
          )}
          <div className={waveStyles.wave}>
          <section className={styles.explore} aria-labelledby="explore-events">
            <h2 id="explore-events">{v.exploreTitle}</h2>
            <div className={styles.categories}>
              {v.types.map((item) => (
                <button
                  type="button"
                  key={item.id}
                  aria-pressed={type === item.id}
                  onClick={() => chooseType(item.id)}
                >
                  <span
                    className={`${styles.categoryCircle} ${styles[item.tone || item.id]}`}
                    aria-hidden="true"
                  >
                    {item.icon}
                  </span>
                  <strong>{item.label}</strong>
                </button>
              ))}
            </div>
          </section>
          {upcoming.length > 0 && (
            <section aria-labelledby="upcoming">
              <div className={styles.sectionHeader}>
                <h2 id="upcoming">Upcoming this week</h2>
              </div>
              <CardRow items={upcoming} variant={v} />
            </section>
          )}
          {v.bandRows && rows}
          </div>
          {!v.bandRows && rows}
          <section aria-labelledby="all-events">
            <div className={styles.sectionHeader}>
              <div>
                <h2 id="all-events">{v.allTitle}</h2>
              </div>
              <p>{location ? location.label : "All locations"}</p>
            </div>

            {filtered.length ? (
              v.places ? (
                <PlaceGrid items={filtered} />
              ) : (
                <div
                  className={`${styles.grid} ${variant !== "events" ? styles.gridFour : ""}`}
                >
                  {filtered.map((event) => (
                    <Card key={event.id} event={event} variant={v} />
                  ))}
                </div>
              )
            ) : (
              <p className={styles.message}>
                Sorry, no {v.noun} found{location ? ` in ${location.label}` : ""}.
                Try a different filter or location.
              </p>
            )}
            <div className={styles.filters} aria-label={`Filters for ${v.noun}`}>
              <label className={styles.typeFilter}>
                <span className={styles.filterLabel}>Filters</span>{" "}
                <select
                  aria-label="Event type"
                  value={type}
                  onChange={(e) => {
                    setType(e.target.value);
                  }}
                >
                  <option value="">All types</option>
                  {v.types.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                  {v.extraTypes.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              {!v.noDates && (
                <label className={styles.mobileDate}>
                  <select
                    aria-label="Event date"
                    value={date}
                    onChange={(e) => {
                      setDate(e.target.value);
                    }}
                  >
                    <option value="">All dates</option>
                    {DATE_FILTERS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {!v.noDates &&
                DATE_FILTERS.map(([value, label]) => (
                  <button
                    className={styles.dateChip}
                    key={value}
                    type="button"
                    aria-pressed={date === value}
                    onClick={() => chooseDate(value)}
                  >
                    {label}
                  </button>
                ))}
              {v.chips.map(([value, label]) => (
                <button
                  className={styles.typeChip}
                  key={value}
                  type="button"
                  aria-pressed={type === value}
                  onClick={() => chooseType(value)}
                >
                  {label}
                </button>
              ))}
              {(v.flags ?? []).map(([value, label]) => (
                <button
                  className={styles.typeChip}
                  key={value}
                  type="button"
                  aria-pressed={flags.includes(value)}
                  onClick={() => chooseFlag(value)}
                >
                  {label}
                </button>
              ))}
            </div>
            {variant === "events" && type === "nightlife" && (
              <p className={styles.sampleNote}>
                Nightlife is not yet a supported event type.
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
