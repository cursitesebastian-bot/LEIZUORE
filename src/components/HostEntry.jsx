"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth/AuthProvider";
import { RequireAuth } from "@/components/auth/guards";
import { host } from "@/lib/api";
import styles from "./ListingDetailPage.module.css";

export function HostLanding() {
  const { status, memberships, openLogin } = useAuth();
  const owner = memberships.some((m) => m.role === "owner");
  const destination = owner ? "/host/dashboard" : memberships.length ? "/host/scan" : "/host/onboarding";
  const label = owner ? "Go to dashboard →" : memberships.length ? "Open scanner →" : "Start hosting →";
  return <div className={styles.page}><h1>Bring people together.</h1><p>List your event, activity, class or place on ZOURE.</p><p>Free listings don&apos;t require verification. Paid listings require verification.</p>{status === "ready" ? <Link href={destination}>{label}</Link> : <button disabled={status === "loading"} onClick={() => openLogin({ reason: "Sign in to start hosting." })}>Sign in to start</button>}</div>;
}

function OnboardingForm() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [form, setForm] = useState({ name: "", type: "organizer", phone: "", bio: "", address: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function change(e) { setForm((old) => ({ ...old, [e.target.name]: e.target.value })); }
  async function submit(e) {
    e.preventDefault(); if (busy) return; setBusy(true); setError("");
    try { await host.createHost(form); }
    catch (err) { setError(err.message || "Could not create your host profile."); setBusy(false); return; }
    try { await refreshUser(); } catch { /* The profile exists; never create it a second time. */ }
    router.push("/host/dashboard");
  }
  return <div className={styles.page}><h1>Your host profile</h1><p>Start with the basics. You can update these later.</p><form onSubmit={submit} className={styles.booking}>
    <label>Host name<input required minLength={2} maxLength={120} name="name" value={form.name} onChange={change} /></label>
    <label>Host type<select name="type" value={form.type} onChange={change}><option value="organizer">Event organizer</option><option value="venue">Venue or activity provider</option><option value="restaurant">Restaurant</option><option value="gym_studio">Gym or studio</option><option value="individual">Individual</option></select></label>
    <label>Phone (optional)<input name="phone" value={form.phone} onChange={change} /></label>
    <label>Address (optional)<input name="address" value={form.address} onChange={change} /></label>
    <label>Short bio (optional)<input name="bio" maxLength={500} value={form.bio} onChange={change} /></label>
    {error && <p role="alert">{error}</p>}<button className={styles.primary} disabled={busy}>{busy ? "Creating…" : "Create profile"}</button>
  </form></div>;
}
export function HostOnboarding() { return <RequireAuth reason="Sign in to set up your host profile."><OnboardingForm /></RequireAuth>; }
