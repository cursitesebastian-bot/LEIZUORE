"use client";

import { useEffect, useRef, useState } from "react";
import { RequireHost } from "@/components/auth/guards";
import { useAuth } from "@/components/auth/AuthProvider";
import { host } from "@/lib/api";
import { formatTime } from "@/lib/format";
import styles from "./HostScannerPage.module.css";

function Scanner() {
  const { memberships } = useAuth();
  const [hostId, setHostId] = useState(memberships[0]?.host_id || "");
  const [choices, setChoices] = useState({ status: "loading", items: [] });
  const [listingId, setListingId] = useState("");
  const [query, setQuery] = useState("");
  const [checkin, setCheckin] = useState(null);
  const [checkinError, setCheckinError] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [camera, setCamera] = useState("idle");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const video = useRef(null);
  const controls = useRef(null);
  const generation = useRef(0);
  const scanning = useRef(false);
  const cameraActive = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    const live = mounted, epoch = generation, scannerControls = controls, active = cameraActive;
    live.current = true;
    return () => { live.current = false; epoch.current++; active.current = false; scannerControls.current?.stop(); scannerControls.current = null; };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        let cursor; const items = [];
        do { const page = await host.scanListings(hostId, { cursor }, { signal: controller.signal }); items.push(...page.items); cursor = page.next_cursor; } while (cursor && !controller.signal.aborted);
        if (!controller.signal.aborted) setChoices({ status: "ready", items });
      } catch (e) { if (!controller.signal.aborted) setChoices({ status: "error", items: [], error: e.message }); }
    }
    if (hostId) load();
    return () => controller.abort();
  }, [hostId]);
  useEffect(() => {
    if (!listingId) return;
    const controller = new AbortController();
    async function load() { try { const data = await host.checkin(listingId, { q: query.trim() || undefined }, { signal: controller.signal }); if (!controller.signal.aborted) { setCheckin(data); setCheckinError(""); } } catch (e) { if (!controller.signal.aborted) setCheckinError(e.message); } }
    load(); const timer = setInterval(load, 5000);
    return () => { clearInterval(timer); controller.abort(); };
  }, [listingId, query, refresh]);

  function stopCamera() {
    generation.current++;
    controls.current?.stop(); controls.current = null;
    scanning.current = false; cameraActive.current = false;
    setCamera("idle");
  }
  async function submitToken(token, selectedId) {
    try { const response = await host.scan({ listing_id: selectedId, token }); if (mounted.current) { setResult(response); setRefresh((n) => n + 1); } }
    catch (e) { if (mounted.current) setError(e.message || "Scan failed. Please try again."); }
    finally { if (mounted.current) setBusy(false); }
  }
  async function startCamera() {
    if (!listingId || cameraActive.current || busy) return;
    cameraActive.current = true;
    setResult(null); setError(""); setCamera("starting"); scanning.current = false;
    const current = ++generation.current;
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera access needs HTTPS or localhost and a supported browser.");
      const { BrowserQRCodeReader } = await import("@zxing/browser");
      const reader = new BrowserQRCodeReader();
      const selectedId = listingId;
      const scanner = await reader.decodeFromConstraints({ audio: false, video: { facingMode: { ideal: "environment" } } }, video.current, (decoded) => {
        if (!decoded || generation.current !== current || scanning.current) return;
        scanning.current = true; cameraActive.current = false;
        generation.current++;
        controls.current?.stop(); controls.current = null;
        setCamera("idle"); setBusy(true);
        submitToken(decoded.getText(), selectedId);
      });
      if (generation.current !== current || !mounted.current) { scanner.stop(); return; }
      controls.current = scanner; setCamera("scanning");
    } catch (e) { if (mounted.current && generation.current === current) { cameraActive.current = false; setCamera("idle"); setError(e.message || "Camera could not start. Check permission or use manual lookup."); } }
  }
  async function checkIn(ticketId) {
    if (busy) return; setBusy(true); setResult(null); setError(""); stopCamera();
    try { const response = await host.checkInTicket(ticketId); if (mounted.current) { setResult(response); setRefresh((n) => n + 1); } }
    catch (e) { if (mounted.current) setError(e.message || "Check-in failed."); }
    finally { if (mounted.current) setBusy(false); }
  }
  return <main className={styles.page}><p className={styles.eyebrow}>Host check-in</p><h1>Scan tickets</h1><p>Select the correct event before checking anyone in.</p>
    {memberships.length > 1 && <label className={styles.label}>Host<select disabled={busy} value={hostId} onChange={(e) => { stopCamera(); setHostId(e.target.value); setChoices({ status: "loading", items: [] }); setListingId(""); setCheckin(null); setResult(null); }}>{memberships.map((m) => <option key={m.host_id} value={m.host_id}>{m.host_name}</option>)}</select></label>}
    {choices.status === "loading" && <p aria-busy="true">Loading events…</p>}
    {choices.status === "error" && <p role="alert">Could not load events: {choices.error}</p>}
    {choices.status === "ready" && choices.items.length === 0 && <p>No events available for check-in.</p>}
    {choices.items.length > 0 && <label className={styles.label}>Event<select disabled={busy} value={listingId} onChange={(e) => { stopCamera(); setListingId(e.target.value); setCheckin(null); setResult(null); setError(""); }}><option value="">Choose an event</option>{choices.items.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}
    {listingId && <><section><h2>Camera</h2><p>Point the camera at one ticket&apos;s QR code.</p><video ref={video} className={styles.video} playsInline muted aria-label="Camera preview" />
      {camera === "idle" ? <button className={styles.primary} onClick={startCamera} disabled={busy}>Start camera</button> : <button onClick={stopCamera}>{camera === "starting" ? "Cancel camera request" : "Stop camera"}</button>}
      {busy && <p role="status">Checking ticket…</p>}{error && <p role="alert">{error}</p>}
      {result && <div role="status" className={`${styles.result} ${result.result === "valid" ? styles.valid : styles.invalid}`}><strong>{result.message}</strong>{result.attendee_name && <p>{result.attendee_name}</p>}{result.ticket_type && <p>{result.ticket_type}</p>}{result.checked_in_at && <p>Checked in at {formatTime(result.checked_in_at)}</p>}</div>}
    </section><section><h2>Manual lookup</h2><p>Find an attendee by name or phone if their QR can&apos;t be scanned.</p><label className={styles.label}>Name or phone<input value={query} onChange={(e) => { setCheckin(null); setQuery(e.target.value); }} /></label>
      {checkinError && <p role="alert">{checkinError}</p>}{!checkin && !checkinError && <p aria-busy="true">Loading check-ins…</p>}
      {checkin && <><p>Checked in: {checkin.counters.checked_in} / {checkin.counters.total}</p>{checkin.attendees.length === 0 && <p>No matching tickets.</p>}{checkin.attendees.map((person) => <div className={styles.person} key={person.ticket_id}><div><strong>{person.name || "Unnamed attendee"}</strong><p>{person.phone || ""} · {person.ticket_type} · {person.status.replace("_", " ")}</p></div><button disabled={busy || person.status !== "valid"} onClick={() => checkIn(person.ticket_id)}>Check in</button></div>)}</>}
    </section></>}
  </main>;
}
export default function HostScannerPage() { return <RequireHost reason="Sign in as a host or invited scanner."><Scanner /></RequireHost>; }
