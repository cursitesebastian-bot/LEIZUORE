"use client";
import { useEffect, useState } from "react";
import { listings } from "@/lib/api";
import ListingCard, { variantForCategory } from "@/components/listing/ListingCard";
import styles from "./Discovery.module.css";

export default function PublicHostPage({ slug }) {
  const [state, setState] = useState({ status: "loading" });
  const [retry, setRetry] = useState(0);
  useEffect(() => { const c = new AbortController(); listings.hostPage(slug, { signal: c.signal }).then((data) => setState({ status: "ready", data })).catch((error) => { if (!c.signal.aborted) setState({ status: "error", error: error.message }); }); return () => c.abort(); }, [slug, retry]);
  if (state.status === "loading") return <div className={styles.page} aria-busy="true">Loading host…</div>;
  if (state.status === "error") return <div className={styles.page} role="alert"><h1>Host unavailable</h1><p>{state.error}</p><button onClick={() => setRetry((n) => n + 1)}>Try again</button></div>;
  const { host, listings: content } = state.data;
  const items = [...content.upcoming, ...content.always_on];
  return <div className={styles.page}><header className={styles.hero}><p className={styles.eyebrow}>Meet your host</p><h1>{host.name}<span>.</span></h1>{host.bio && <p>{host.bio}</p>}</header><h2>Listings</h2>{items.length ? <div className={styles.grid}>{items.map((item) => <ListingCard key={item.id} listing={item} variant={variantForCategory(item.category)} />)}</div> : <p>No published listings yet.</p>}</div>;
}
