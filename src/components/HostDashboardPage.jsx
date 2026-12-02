"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { host } from "@/lib/api";
import { formatNpr } from "@/lib/format";
import { useAuth } from "@/components/auth/AuthProvider";
import { RequireHost } from "@/components/auth/guards";
import styles from "./Discovery.module.css";

function DashboardContent() {
  const { memberships } = useAuth();
  const [selected, setSelected] = useState("");
  const [state, setState] = useState({ status: "loading" });
  const [retry, setRetry] = useState(0);
  const owners = memberships.filter((membership) => membership.role === "owner");
  const active = selected || owners[0]?.host_id;
  useEffect(() => {
    if (!active) return;
    const c = new AbortController();
    Promise.all([host.dashboard(active, { signal: c.signal }), host.listings(active, {}, { signal: c.signal })]).then(([summary, rows]) => setState({ status: "ready", summary, rows })).catch((e) => { if (!c.signal.aborted) setState({ status: "error", error: e.message }); });
    return () => c.abort();
  }, [active, retry]);
  return <div className={styles.page}><header className={styles.hero}><p className={styles.eyebrow}>Your host space</p><h1>Dashboard<span>.</span></h1></header>
    {owners.length > 1 && <label>Host <select value={active} onChange={(e) => { setSelected(e.target.value); setState({ status: "loading" }); }}>{owners.map((m) => <option key={m.host_id} value={m.host_id}>{m.host_name}</option>)}</select></label>}
    {state.status === "loading" && <p aria-busy="true">Loading dashboard…</p>}
    {state.status === "error" && <div role="alert"><p>{state.error}</p><button onClick={() => setRetry((n) => n + 1)}>Try again</button></div>}
    {state.status === "ready" && <><h2>At a glance</h2><div className={styles.typeGrid}><div className={styles.message}>Live listings<br /><strong>{state.summary.live_listings}</strong></div><div className={styles.message}>Tickets sold<br /><strong>{state.summary.tickets_sold}</strong></div><div className={styles.message}>Revenue<br /><strong>{formatNpr(state.summary.gross_npr)}</strong></div><div className={styles.message}>Checked in today<br /><strong>{state.summary.checked_in_today}</strong></div></div><section><h2>Your listings</h2><p><Link href="/host/scan">Open scanner →</Link></p>{memberships.find((m) => m.host_id === active)?.role === "owner" && <Link href={`/host/listings/new?host=${encodeURIComponent(active)}`}>Create a draft →</Link>}{state.rows.items.length === 0 && <p>No listings yet.</p>}{state.rows.items.map((item) => <div className={styles.message} key={item.id}><strong><Link href={`/host/listings/${item.id}`}>{item.title || "Untitled draft"}</Link></strong><p>{item.category} · {item.status.replace("_", " ")}</p></div>)}{state.rows.next_cursor && <p>Only the first page of listings is shown.</p>}<p>Schedule, pricing and publishing are not connected here yet.</p></section></>}
  </div>;
}
export default function HostDashboardPage() { return <RequireHost owner><DashboardContent /></RequireHost>; }
