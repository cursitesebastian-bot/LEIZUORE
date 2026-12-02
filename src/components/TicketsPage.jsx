"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import { bookings } from "@/lib/api";
import { formatWhen } from "@/lib/format";
import { RequireAuth } from "@/components/auth/guards";
import styles from "./ListingDetailPage.module.css";

function TicketsContent({ id }) {
  const [state, setState] = useState({ status: "loading" });
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    const read = id ? bookings.get(id, { signal: c.signal }) : bookings.mine({ scope: "all" }, { signal: c.signal });
    read.then((data) => setState({ status: "ready", items: id ? [data] : data.items, cursor: !id && data.next_cursor })).catch((error) => { if (!c.signal.aborted) setState({ status: "error", error: error.message }); });
    return () => c.abort();
  }, [id, retry]);
  return <div className={styles.page}><h1>Your tickets</h1>
    {state.status === "loading" && <p aria-busy="true">Loading your tickets…</p>}
    {state.status === "error" && <div role="alert"><p>{state.error}</p><button onClick={() => setRetry((n) => n + 1)}>Try again</button></div>}
    {state.status === "ready" && state.items.length === 0 && <p>No bookings yet. <Link href="/events">Find something to do</Link>.</p>}
    {state.status === "ready" && state.items.map((item) => <section key={item.id}><h2><Link href={`/account/tickets/${item.id}`}>{item.listing.title}</Link></h2><p>{formatWhen(item.slot.starts_at)} · {item.status}</p><p>{item.listing.venue_name}</p>{id && item.tickets.map((ticket) => <div className={styles.ticket} key={ticket.id}>{ticket.qr_token && <QRCodeSVG value={ticket.qr_token} size={180} />}<p>{ticket.ticket_type_name} · {ticket.status}</p><p>Code: {ticket.short_code}</p></div>)}</section>)}
    {state.cursor && <p>More bookings are available, but pagination is not yet supported on this screen.</p>}
  </div>;
}
export default function TicketsPage({ id }) { return <RequireAuth reason="Sign in to see your tickets."><TicketsContent id={id} /></RequireAuth>; }
