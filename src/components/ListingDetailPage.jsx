"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import { bookings, listings, newIdempotencyKey } from "@/lib/api";
import { formatNpr, formatWhen, kathmanduDate } from "@/lib/format";
import { useAuth } from "@/components/auth/AuthProvider";
import styles from "./ListingDetailPage.module.css";

export default function ListingDetailPage({ slug, category }) {
  const [state, setState] = useState({ status: "loading" });
  const [slotId, setSlotId] = useState("");
  const [typeId, setTypeId] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [partySize, setPartySize] = useState(1);
  const [booking, setBooking] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const attemptKey = useRef(null);
  const { status: authStatus, openLogin } = useAuth();

  useEffect(() => {
    const c = new AbortController();
    async function load() {
      try {
        const detail = await listings.detail(slug, { signal: c.signal });
        if (detail.category !== category) { setState({ status: "missing" }); return; }
        const from = detail.kind === "one_time" && detail.starts_at ? kathmanduDate(detail.starts_at) : undefined;
        const slotData = await listings.slots(slug, { from }, { signal: c.signal });
        if (c.signal.aborted) return;
        setState({ status: "ready", detail, slots: slotData.slots });
        const firstSlot = slotData.slots.find((slot) => slot.status === "open");
        const firstType = detail.ticket_types.find((type) => type.sale_status === "on_sale");
        setSlotId(firstSlot?.id || ""); setTypeId(firstType?.id || "");
      } catch (e) { if (!c.signal.aborted) setState({ status: e.status === 404 ? "missing" : "error", error: e.message }); }
    }
    load(); return () => c.abort();
  }, [slug, category, attempt]);

  function change(setter, value) { attemptKey.current = null; setter(value); }
  async function book() {
    if (busy) return;
    const detail = state.detail;
    const type = detail.ticket_types.find((item) => item.id === typeId);
    if (!type || !slotId) { setError("Choose an available time and ticket."); return; }
    if (type.price_npr > 0) { setError("Online payments are not available here yet."); return; }
    setBusy(true); setError("");
    attemptKey.current ||= newIdempotencyKey();
    try {
      const result = await bookings.create({ listing_id: detail.id, slot_id: slotId, items: [{ ticket_type_id: typeId, quantity }], ...(["table", "group"].includes(type.kind) ? { party_size: partySize } : {}) }, { idempotencyKey: attemptKey.current });
      setBooking(result);
    } catch (e) { setError(e.message || "Your booking could not be completed."); }
    finally { setBusy(false); }
  }
  function startBooking() {
    if (authStatus === "loading") return;
    if (authStatus !== "ready") { openLogin({ reason: "Sign in to book. Your selection will stay here.", onSuccess: book }); return; }
    book();
  }

  if (state.status === "loading") return <div className={styles.page} aria-busy="true"><div className={styles.skeleton} /><p>Loading listing…</p></div>;
  if (state.status === "missing") return <div className={styles.page}><h1>Listing not found</h1><p>It may no longer be available.</p><Link href={`/${category}`}>Back to {category}</Link></div>;
  if (state.status === "error") return <div className={styles.page} role="alert"><h1>Couldn&apos;t load this listing</h1><p>{state.error}</p><button onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>;
  const { detail, slots } = state;
  const type = detail.ticket_types.find((item) => item.id === typeId);
  const selectedSlot = slots.find((item) => item.id === slotId);
  const inventory = selectedSlot?.tickets.find((item) => item.ticket_type_id === typeId);
  const menuImages = Array.isArray(detail.attributes?.menu_images) ? detail.attributes.menu_images : [];
  const cuisines = Array.isArray(detail.attributes?.cuisines) ? detail.attributes.cuisines : [];
  const offers = Array.isArray(detail.attributes?.offers) ? detail.attributes.offers : [];
  const hours = detail.schedule?.hours;
  const unavailable = detail.booking_status !== "open" || !selectedSlot || !type || !inventory?.on_sale || inventory.remaining < quantity;
  return <div className={styles.page}>
    <Link className={styles.back} href={`/${category}`}>← Back to {category}</Link>
    <div className={styles.columns}><div>
      {detail.cover_image_url && <div className={styles.cover}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={detail.cover_image_url} alt="" />
      </div>}
      <p className={styles.eyebrow}>{category}</p><h1>{detail.title}</h1>
      <p className={styles.muted}>Hosted by <Link href={`/host/${detail.host.slug}`}>{detail.host.name}</Link></p>
      {category === "bites" && cuisines.length > 0 && <p>{cuisines.join(" · ")}</p>}
      <p>{detail.kind === "one_time" ? formatWhen(detail.starts_at) : detail.schedule_summary?.label || "Multiple slots"}</p>
      <p>{[detail.venue_name, detail.address].filter(Boolean).join(", ") || (detail.is_online ? "Online" : "")}</p>
      {detail.lat != null && detail.lng != null && <a target="_blank" rel="noreferrer" href={`https://www.google.com/maps/search/?api=1&query=${detail.lat},${detail.lng}`}>Open map ↗</a>}
      {detail.description && <section><h2>About</h2><p className={styles.description}>{detail.description}</p></section>}
      {category === "bites" && hours && <section><h2>Opening hours</h2>{Object.entries(hours).map(([day, windows]) => <p key={day}>{day.toUpperCase()}: {Array.isArray(windows) && windows.length ? windows.map((window) => `${window.open}–${window.close}`).join(", ") : "Closed"}</p>)}</section>}
      {category === "bites" && offers.length > 0 && <section><h2>Offers and specials</h2><ul>{offers.map((offer, i) => <li key={`${offer}-${i}`}>{offer}</li>)}</ul></section>}
      {category === "bites" && menuImages.length > 0 && <section><h2>Menu</h2><div className={styles.gallery}>{menuImages.map((url, i) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={`${url}-${i}`} src={url} alt={`Menu page ${i + 1}`} loading="lazy" />
      ))}</div></section>}
      {category === "bites" && detail.host.phone && <section><h2>Contact</h2><a href={`tel:${detail.host.phone}`}>{detail.host.phone}</a></section>}
      {detail.whats_included.length > 0 && <section><h2>What&apos;s included</h2><ul>{detail.whats_included.map((item) => <li key={item}>{item}</li>)}</ul></section>}
      {(detail.rules || detail.age_min != null) && <section><h2>Good to know</h2>{detail.age_min != null && <p>Minimum age: {detail.age_min}</p>}{detail.rules && <p>{detail.rules}</p>}</section>}
      <section><h2>Cancellation</h2><p>{detail.cancellation_policy.text}</p></section>
      {detail.images.length > 0 && <section><h2>Gallery</h2><div className={styles.gallery}>{detail.images.map((image) => (
        // Images are already resized by the backend.
        // eslint-disable-next-line @next/next/no-img-element
        <img key={image.url} src={image.url} alt="" loading="lazy" />
      ))}</div></section>}
    </div><aside className={styles.booking}>
      {booking ? <div role="status"><h2>You&apos;re booked</h2><p>Your booking is confirmed. Keep your ticket for check-in.</p>{booking.tickets.map((ticket) => <div key={ticket.id} className={styles.ticket}><QRCodeSVG value={ticket.qr_token} size={180} /><p>{ticket.ticket_type_name}</p><p>Code: {ticket.short_code}</p></div>)}<Link href="/account/tickets">Your tickets</Link></div> : <>
        <h2>Make a plan</h2><label>Time<select value={slotId} onChange={(e) => change(setSlotId, e.target.value)}><option value="">Choose a time</option>{slots.map((slot) => <option value={slot.id} disabled={slot.status !== "open"} key={slot.id}>{formatWhen(slot.starts_at)}{slot.status !== "open" ? ` · ${slot.status.replace("_", " ")}` : ""}</option>)}</select></label>
        <label>Ticket<select value={typeId} onChange={(e) => change(setTypeId, e.target.value)}><option value="">Choose a ticket</option>{detail.ticket_types.map((item) => <option value={item.id} key={item.id} disabled={item.sale_status !== "on_sale"}>{item.name} · {item.price_npr ? formatNpr(item.price_npr) : "Free"}</option>)}</select></label>
        <label>Quantity<input type="number" min="1" max={type?.max_per_user || 1} value={quantity} onChange={(e) => change(setQuantity, Number(e.target.value))} /></label>
        {type && ["table", "group"].includes(type.kind) && <label>Party size<input type="number" min={type.party_min || 1} max={type.party_max || 100} value={partySize} onChange={(e) => change(setPartySize, Number(e.target.value))} /></label>}
        {inventory && <p className={styles.muted}>{inventory.remaining === 0 ? "Sold out" : inventory.remaining <= 5 ? `Only ${inventory.remaining} left` : "Available"}</p>}
        {type?.price_npr > 0 && <p className={styles.muted}>Paid checkout is not available yet.</p>}
        {error && <p role="alert">{error}</p>}
        <button className={styles.primary} type="button" disabled={busy || unavailable || authStatus === "loading" || type?.price_npr > 0 || quantity < 1 || quantity > (type?.max_per_user || 0) || (type?.kind === "table" && (!Number.isInteger(partySize) || partySize < (type.party_min || 1) || partySize > (type.party_max || 100)))} onClick={startBooking}>{busy ? "Booking…" : type?.kind === "table" ? "Book free table" : "Book free ticket"}</button>
      </>}
    </aside></div>
  </div>;
}
