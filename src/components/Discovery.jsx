"use client";

/* Public listing covers are already resized by the API. */
/* eslint-disable @next/next/no-img-element */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Drawer from "@/components/ui/Drawer";
import { WhenLabel, PriceLabel } from "@/components/listing/labels";
import { listings } from "@/lib/api";
import { kathmanduDate, kathmanduWeekend } from "@/lib/format";
import { useLocation, locationParams } from "@/components/LocationContext";
import ListingCard from "@/components/listing/ListingCard";
import BitesFeatured from "@/components/BitesFeatured";
import styles from "./Destination.module.css";

// Fallback navigation, not listings: IDs match the backend taxonomy. Live schema takes precedence.
const FALLBACK_TYPES = {
  events: [["festival", "Festivals"], ["meetup", "Meetups"], ["market", "Markets"], ["workshop", "Workshops"], ["community", "Community"]],
  activities: [["escape_room", "Escape rooms"], ["gaming", "Gaming & arcades"], ["bowling_sports", "Bowling & sports"], ["adventure", "Adventure"], ["kids_play", "Kids play"], ["workshop_class", "Workshops & classes"], ["vr", "VR"], ["karting", "Karting"]],
  fitness: [["run_club", "Run clubs"], ["gym_studio", "Gyms & studios"], ["yoga", "Yoga"], ["climbing", "Climbing"], ["team_sports", "Team sports"], ["class", "Classes"]],
  shows: [["music", "Music"], ["comedy", "Comedy"], ["theatre", "Theatre"], ["film", "Film"], ["festival", "Festivals"]],
  bites: [["restaurant", "Restaurants"], ["cafe", "Cafes"], ["bar", "Bars"], ["food_festival", "Food festivals"]],
};
const TITLES = { events: "Events", activities: "Activities", fitness: "Fitness", shows: "Shows", bites: "Bites" };
const DRAWINGS = [
  <><circle cx="24" cy="24" r="13" /><path d="M24 15v18M15 24h18" /></>,
  <><rect x="9" y="14" width="30" height="20" rx="7" /><path d="M16 24h8m-4-4v8m11-6h.1m4 4h.1" /></>,
  <><path d="M11 36 22 12l7 14 4-8 5 18H11Z" /><path d="M17 30h18" /></>,
  <><circle cx="24" cy="24" r="14" /><path d="M17 18c4 4 10 4 14 0M18 29c4-4 8-4 12 0" /></>,
  <><path d="M12 33h24M15 33V19l9-7 9 7v14M20 33v-9h8v9" /></>,
  <><path d="M15 13h18v22H15zM19 19h10M19 24h10M19 29h6" /></>,
];

const TYPE_ICONS = {
  festival: <><path d="m24 8 3 10 10 3-10 3-3 10-3-10-10-3 10-3 3-10ZM11 32l-2 5M36 10l2-3" /></>,
  meetup: <><path d="M10 12h28v19H23l-7 6v-6h-6z" /><path d="M16 19h16M16 24h11" /></>,
  market: <><path d="M10 20h28l-3-9H13l-3 9ZM13 20v17h22V20M19 37V27h10v10" /></>,
  workshop: <><path d="m13 33 19-19 4 4-19 19h-4v-4ZM27 19l4 4" /></>,
  community: <><circle cx="17" cy="18" r="5" /><circle cx="31" cy="18" r="5" /><path d="M8 36c0-6 4-10 9-10s9 4 9 10M26 28c5-3 14 0 14 8" /></>,
  escape_room: <><path d="M15 38V10h18v28M11 38h26M28 24h.1" /></>,
  gaming: <><rect x="9" y="14" width="30" height="20" rx="7" /><path d="M15 24h8m-4-4v8m12-6h.1m4 4h.1" /></>,
  bowling_sports: <><circle cx="24" cy="25" r="13" /><circle cx="20" cy="20" r="1" /><circle cx="25" cy="18" r="1" /><circle cx="29" cy="21" r="1" /></>,
  adventure: <><path d="M7 36 20 11l7 14 4-8 10 19H7ZM15 28h20" /></>,
  kids_play: <><path d="m24 8 11 12-11 12-11-12L24 8ZM24 32v4c0 3 4 4 6 2" /></>,
  workshop_class: <><path d="m13 33 19-19 4 4-19 19h-4v-4ZM27 19l4 4" /></>,
  vr: <><rect x="8" y="16" width="32" height="17" rx="6" /><path d="M17 21v7m14-7v7M20 33l4-4 4 4" /></>,
  karting: <><circle cx="24" cy="24" r="14" /><circle cx="24" cy="24" r="4" /><path d="M10 22h10m8 0h10M24 28v10" /></>,
  run_club: <><circle cx="27" cy="10" r="3" /><path d="m22 17 7-2 5 5m-12-3-5 6 6 3 4 10m-4-10-6 9m9-18 1 7 7 2" /></>,
  gym_studio: <><path d="m12 16 4-4 20 20-4 4L12 16ZM8 20l8-8M32 36l8-8M9 16l3-3m24 22 3-3" /></>,
  yoga: <><circle cx="24" cy="13" r="3" /><path d="M24 17v11M24 22l-8-4m8 4 8-4M24 29c-5 0-8-5-12-4 0 7 5 11 12 11s12-4 12-11c-4-1-7 4-12 4Z" /></>,
  climbing: <><path d="M7 36 20 11l7 14 4-8 10 19H7ZM15 28h20" /></>,
  team_sports: <><circle cx="24" cy="24" r="14" /><path d="m24 15 5 4-2 6h-6l-2-6 5-4ZM10 23l9-4M38 23l-9-4M17 37l4-12m10 12-4-12" /></>,
  class: <><rect x="10" y="12" width="28" height="26" rx="3" /><path d="M16 9v7m16-7v7M10 20h28M16 26h5m5 0h5m-15 6h5" /></>,
  music: <><path d="M20 32V14l14-3v17" /><circle cx="16" cy="33" r="4" /><circle cx="30" cy="29" r="4" /></>,
  comedy: <><path d="M11 14h26v10c0 8-6 13-13 13s-13-5-13-13V14ZM17 21h.1m14 0h.1M17 27c4 6 10 6 14 0" /></>,
  theatre: <><path d="M10 11h28v26H10zM10 18c8 0 12-3 14-7 2 4 6 7 14 7M24 11v6M16 29h16" /></>,
  film: <><path d="M10 18h28v19H10zM10 18l4-9 25 5-2 6M18 11l3 7m8-4 3 7" /></>,
  restaurant: <><path d="M14 10v12m-4-12v8c0 4 8 4 8 0v-8M14 22v16M31 38V10c-5 3-6 11-6 15h6" /></>,
  cafe: <><path d="M11 18h23v8a11 11 0 0 1-23 0v-8ZM34 20h3a4 4 0 0 1 0 8h-3M10 38h25M18 9v5m8-5v5" /></>,
  bar: <><path d="M9 12h30L24 27 9 12ZM24 27v10m-7 0h14" /></>,
  food_festival: <><path d="M14 10v12m-4-12v8c0 4 8 4 8 0v-8M14 22v16M31 38V10c-5 3-6 11-6 15h6" /></>,
};

function TypeArt({ type, index, image }) {
  return <span className={styles.typeArt} aria-hidden="true">{image ? <img src={image} alt="" loading="lazy" /> : <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{TYPE_ICONS[type] || DRAWINGS[index % DRAWINGS.length]}</svg>}</span>;
}

function tomorrow() { return kathmanduDate(new Date(Date.now() + 24 * 60 * 60 * 1000)); }

export default function Discovery({ category }) {
  const { location, openPicker } = useLocation();
  const [schema, setSchema] = useState(null);
  const [subtype, setSubtype] = useState("");
  const [filters, setFilters] = useState({});
  const [near, setNear] = useState(false);
  const [date, setDate] = useState("");
  const [quickDate, setQuickDate] = useState("");
  const [weekend, setWeekend] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [state, setState] = useState({ status: "loading", items: [], cursor: null });
  const [retry, setRetry] = useState(0);
  const [more, setMore] = useState(false);
  const [featured, setFeatured] = useState({ status: "loading", items: [] });
  const params = useMemo(() => ({ category, ...locationParams(location), ...filters, ...(subtype ? { subtype } : {}), ...(date ? { date } : {}), ...(weekend || {}), ...(near && location?.lat != null && location?.lng != null ? { radius_km: 5 } : {}), ...(category === "fitness" ? { include: "week_slots" } : {}), limit: 24 }), [category, location, filters, subtype, date, weekend, near]);
  const key = JSON.stringify(params);
  const featuredKey = JSON.stringify({ category: "bites", kind: "always_on", ...locationParams(location), sort: "trending", limit: 4 });

  useEffect(() => { const c = new AbortController(); listings.schema({ signal: c.signal }).then(setSchema).catch(() => {}); return () => c.abort(); }, []);
  useEffect(() => {
    const c = new AbortController();
    setState({ status: "loading", items: [], cursor: null });
    listings.list(JSON.parse(key), { signal: c.signal }).then((data) => setState({ status: "ready", items: data.items, cursor: data.next_cursor })).catch((error) => { if (!c.signal.aborted) setState({ status: "error", items: [], error: error.message, code: error.code }); });
    return () => c.abort();
  }, [key, retry]);
  useEffect(() => {
    if (category !== "bites") return;
    const c = new AbortController();
    setFeatured({ status: "loading", items: [] });
    listings.list(JSON.parse(featuredKey), { signal: c.signal })
      .then((data) => setFeatured({ status: "ready", items: data.items }))
      .catch((error) => { if (!c.signal.aborted) setFeatured({ status: "error", items: [], error: error.message, code: error.code }); });
    return () => c.abort();
  }, [category, featuredKey, retry]);

  async function loadMore() {
    if (!state.cursor || more) return;
    setMore(true);
    try { const next = await listings.list({ ...params, cursor: state.cursor }); setState((s) => ({ ...s, items: [...s.items, ...next.items], cursor: next.next_cursor, moreError: null })); }
    catch (error) { setState((s) => ({ ...s, moreError: error.message })); }
    finally { setMore(false); }
  }
  const types = schema?.categories?.find((item) => item.id === category)?.subtypes ?? FALLBACK_TYPES[category].map(([id, label]) => ({ id, label }));
  const specs = schema?.filters?.[category];
  const fields = Array.isArray(specs) ? specs : [...(specs?._common ?? []), ...(specs?.[subtype] ?? [])];
  // Location is controlled only by the header; type and date already have their own controls.
  const excluded = new Set(["area", "lat", "lng", "radius_km", "distance", "subtype", "date", "from", "to"]);
  const uniqueFields = fields.filter((item, index) => fields.findIndex((other) => other.key === item.key) === index && !excluded.has(item.key));
  const title = TITLES[category];
  function updateFilter(name, value) { setFilters((current) => ({ ...current, [name]: value || undefined })); }
  function changeType(value) { setSubtype(value); setFilters({}); }
  function clearFilters() { setFilters({}); setDate(""); setQuickDate(""); setWeekend(null); setNear(false); changeType(""); }
  function setDay(value) { setWeekend(null); setQuickDate(value); setDate(value === "today" ? kathmanduDate(Date.now()) : tomorrow()); }

  return <div className={styles.page}>
    <h1 className={styles.pageTitle}>{title}</h1>
    {(location?.lat == null || location?.lng == null) && <p className={styles.locationNotice}>{location ? "This location has no coordinates. Showing everything; choose a mapped location to see what's nearby." : "Showing everything. Choose your location in the header to see what's near you."}</p>}
    {category === "bites" ? <BitesFeatured state={featured} onRetry={() => setRetry((n) => n + 1)} /> : state.status === "loading" && <div className={styles.featureSkeleton} aria-label="Loading featured listings" aria-busy="true" />}
    {category !== "bites" && state.status === "ready" && state.items.length > 0 && <section className={styles.featureSection} aria-label={`Featured ${title}`}><div className={styles.featureRail}>{state.items.slice(0, 4).map((item, index) => <Link href={`/${item.category}/${item.slug}`} key={item.id} className={styles.feature}>
      <div className={styles.featureCopy}><span className={styles.featureKicker}>Explore {title}</span><span className={styles.featureTitle}>{item.title}</span><span className={styles.featureMeta}><WhenLabel listing={item} /></span><span className={styles.featureMeta}>{[item.venue_name, item.area].filter(Boolean).join(", ")}</span><PriceLabel listing={item} /><span className={styles.featureAction}>View details <span aria-hidden="true">→</span></span></div>
      <div className={styles.featureImage}>{item.cover_image_url ? <img src={item.cover_image_url} alt="" loading={index === 0 ? "eager" : "lazy"} /> : <span aria-hidden="true">{item.title?.slice(0, 1)}</span>}</div>
    </Link>)}</div></section>}
    <section className={styles.typesSection} aria-labelledby="explore-types"><h2 id="explore-types">Explore {title}</h2><div className={styles.typeRail}>
      {types.map((type, index) => { const image = state.items.find((item) => item.subtype === type.id && item.cover_image_url)?.cover_image_url; return <button key={type.id} type="button" className={styles.typeTile} aria-pressed={subtype === type.id} onClick={() => changeType(subtype === type.id ? "" : type.id)}><TypeArt type={type.id} index={index} image={image} /><span>{type.label}</span></button>; })}
    </div></section>
    <section className={styles.results} aria-labelledby="all-listings"><div className={styles.resultsHead}><h2 id="all-listings">{category === "bites" ? (location?.lat != null && location?.lng != null ? (location.label === "Near me" ? "Places near you" : `Places near ${location.label}`) : "Places across Nepal") : `All ${title}`}</h2></div>
      <div className={styles.chips} aria-label="Quick filters">
        <button type="button" onClick={() => setDrawerOpen(true)}>Filters <span aria-hidden="true">☰</span></button>
        <button type="button" aria-pressed={near} onClick={() => { if (location?.lat == null || location?.lng == null) { openPicker({ hint: "Choose a location with coordinates to filter by distance." }); return; } setNear(!near); }}>Under 5 km</button>
        {category === "bites" ? <>
          <button type="button" aria-pressed={Boolean(filters.open_now)} onClick={() => updateFilter("open_now", !filters.open_now)}>Open now</button>
          <button type="button" aria-pressed={Boolean(filters.table_tonight)} onClick={() => updateFilter("table_tonight", !filters.table_tonight)}>Table tonight</button>
          <button type="button" aria-pressed={Boolean(filters.has_offers)} onClick={() => updateFilter("has_offers", !filters.has_offers)}>Offers</button>
        </> : <>
          <button type="button" aria-pressed={quickDate === "today"} onClick={() => setDay("today")}>Today</button>
          <button type="button" aria-pressed={quickDate === "tomorrow"} onClick={() => setDay("tomorrow")}>Tomorrow</button>
          <button type="button" aria-pressed={Boolean(weekend)} onClick={() => { setDate(""); setQuickDate(""); setWeekend(kathmanduWeekend(Date.now())); }}>This weekend</button>
        </>}
        {(date || weekend || near || subtype || Object.values(filters).some(Boolean)) && <button type="button" onClick={clearFilters}>Clear all</button>}
      </div>
      {state.status === "loading" && <div className={styles.grid} aria-label="Loading listings" aria-busy="true">{[1, 2, 3, 4].map((n) => <div key={n} className={styles.cardSkeleton} />)}</div>}
      {state.status === "error" && <div role="alert" className={styles.message}><p>{state.error || "Could not load listings."}</p><button type="button" onClick={() => setRetry((n) => n + 1)}>Try again</button></div>}
      {state.status === "ready" && !state.items.length && <div className={styles.message}><p>No listings match yet.</p><button type="button" onClick={clearFilters}>Clear filters</button></div>}
      {state.status === "ready" && state.items.length > 0 && <><div className={`${styles.grid} ${category === "bites" ? styles.diningGrid : ""}`}>{state.items.map((listing) => <ListingCard key={listing.id} listing={listing} variant={category === "bites" ? "place" : "standard"} discovery destination className={category === "bites" ? styles.diningCard : styles.posterCard} />)}</div>{state.moreError && <p role="alert">{state.moreError}</p>}{state.cursor && <button type="button" className={styles.more} disabled={more} onClick={loadMore}>{more ? "Loading…" : "Show more"}</button>}</>}
    </section>
    <Drawer open={drawerOpen} onClose={() => setDrawerOpen(false)} title="Filters" size="sm" className={styles.drawer} footer={<div className={styles.drawerActions}><button type="button" onClick={clearFilters}>Clear all</button><button type="button" onClick={() => setDrawerOpen(false)}>Show results</button></div>}>
      <div className={styles.filterFields}><label>Choose a date<input type="date" value={date} onChange={(e) => { setWeekend(null); setQuickDate(""); setDate(e.target.value); }} /></label>{uniqueFields.map((field) => <label key={field.key}>{field.type === "toggle" ? <span><input type="checkbox" checked={Boolean(filters[field.key])} onChange={(e) => updateFilter(field.key, e.target.checked ? true : undefined)} /> {field.label}</span> : <>{field.label}{field.options ? <select value={filters[field.key] || ""} onChange={(e) => updateFilter(field.key, e.target.value)}><option value="">Any</option>{field.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select> : <input type="number" min="0" value={filters[field.key] || ""} onChange={(e) => updateFilter(field.key, e.target.value)} />}</>}</label>)}</div>
    </Drawer>
  </div>;
}
