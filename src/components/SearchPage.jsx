"use client";

import { useEffect, useState } from "react";
import { listings } from "@/lib/api";
import { useLocation, locationParams } from "@/components/LocationContext";
import ListingCard from "@/components/listing/ListingCard";
import styles from "./Discovery.module.css";

export default function SearchPage() {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [state, setState] = useState({ status: "idle", items: [] });
  const [retry, setRetry] = useState(0);
  const { location } = useLocation();
  const params = JSON.stringify({ ...locationParams(location), q: query, limit: 50 });
  useEffect(() => {
    if (!query) return;
    const c = new AbortController();
    listings.list(JSON.parse(params), { signal: c.signal }).then((data) => setState({ status: "ready", items: data.items, cursor: data.next_cursor })).catch((e) => { if (!c.signal.aborted) setState({ status: "error", error: e.message, items: [] }); });
    return () => c.abort();
  }, [params, query, retry]);
  return <div className={styles.page}><header className={styles.hero}><p className={styles.eyebrow}>Find your plan</p><h1>Search<span>.</span></h1></header>
    <form onSubmit={(e) => { e.preventDefault(); const value = input.trim(); if (value && value === query) setRetry((n) => n + 1); setQuery(value); setState({ status: value ? "loading" : "idle", items: [] }); }} className={styles.searchForm}><label htmlFor="search-query">Search events, activities, places and more</label><div><input id="search-query" value={input} onChange={(e) => setInput(e.target.value)} placeholder="What are you looking for?" /><button type="submit">Search</button></div></form>
    {state.status === "idle" && <p>Search by name, venue or area.</p>}
    {state.status === "loading" && <p aria-busy="true">Searching…</p>}
    {state.status === "error" && <div role="alert"><p>{state.error}</p><button onClick={() => setRetry((n) => n + 1)}>Try again</button></div>}
    {state.status === "ready" && !state.items.length && <p>No matches. Try another search.</p>}
    {state.items.length > 0 && <div className={styles.grid}>{state.items.map((item) => <ListingCard key={item.id} listing={item} />)}</div>}
    {state.cursor && <p>Showing the first 50 results. Narrow your search to see more.</p>}
  </div>;
}
