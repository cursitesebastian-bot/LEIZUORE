"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/host/api";
import { ORGANIZER_TYPES } from "@/lib/host/format";
import { Button, Field, Notice, PageHeader, Segmented } from "./ui";
import { RequireHost, useHostAuth } from "./HostAuth";
import ImageUpload from "./ImageUpload";
import styles from "./OrganizerProfile.module.css";

const asUrl = (v) => (v.trim() ? (/^https?:\/\//i.test(v.trim()) ? v.trim() : `https://${v.trim()}`) : null);

function Form() {
  const router = useRouter();
  const { refreshUser } = useHostAuth();
  const [form, setForm] = useState({
    name: "", type: "club", logo_url: null, bio: "", phone: "", instagram: "", facebook: "", address: "", lat: null, lng: null,
  });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [locating, setLocating] = useState(false);
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target?.value ?? e }));

  function locate() {
    if (!navigator.geolocation) return setFormError("This browser can't share your location. You can still continue.");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setForm((f) => ({ ...f, lat: +coords.latitude.toFixed(6), lng: +coords.longitude.toFixed(6) }));
        setLocating(false);
      },
      () => {
        setFormError("We couldn't get your location. You can still continue.");
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  async function submit(e) {
    e.preventDefault();
    const next = {};
    if (form.name.trim().length < 2) next.name = "Enter your organizer name (at least 2 characters).";
    if (form.phone && !/^(\+977)?9[78]\d{8}$/.test(form.phone.replace(/[\s-]/g, ""))) next.phone = "Enter a Nepali mobile number like 98XXXXXXXX.";
    setErrors(next);
    if (Object.keys(next).length) return;

    setBusy(true);
    setFormError("");
    try {
      await api.createOrganizer({
        name: form.name.trim(),
        type: form.type,
        logo_url: form.logo_url,
        bio: form.bio.trim() || null,
        phone: form.phone.replace(/[\s-]/g, "") || null,
        social_links: { instagram: asUrl(form.instagram), facebook: asUrl(form.facebook) },
        address: form.address.trim() || null,
        lat: form.lat,
        lng: form.lng,
      });
      await refreshUser();
      router.replace("/host/dashboard");
    } catch (err) {
      setFormError(err.message);
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Set up your" highlight="profile" text="This is what people see on your events. You can change it later." />
      <form className={styles.form} onSubmit={submit} noValidate>
        <Field label="Organizer name" value={form.name} onChange={set("name")} error={errors.name} autoComplete="organization" placeholder="Lalitpur Runners" required />
        <Segmented label="What best describes you?" options={ORGANIZER_TYPES} value={form.type} onChange={set("type")} />
        <ImageUpload label="Logo" kind="logo" round value={form.logo_url} onChange={set("logo_url")} hint="Optional. JPG, PNG or WebP, up to 5 MB." />
        <Field label="Short bio" multiline maxLength={500} value={form.bio} onChange={set("bio")} hint="One or two lines about what you host." />
        <Field label="Contact phone" type="tel" inputMode="numeric" value={form.phone} onChange={set("phone")} error={errors.phone} placeholder="98XXXXXXXX" hint="Shown to people who book. Optional." />
        <div className={styles.two}>
          <Field label="Instagram" inputMode="url" value={form.instagram} onChange={set("instagram")} placeholder="instagram.com/yourname" />
          <Field label="Facebook" inputMode="url" value={form.facebook} onChange={set("facebook")} placeholder="facebook.com/yourpage" />
        </div>
        <Field label="Address" value={form.address} onChange={set("address")} placeholder="Jawalakhel, Lalitpur" autoComplete="street-address" />
        <div className={styles.pin}>
          <Button variant="secondary" loading={locating} onClick={locate}>Use my current location</Button>
          <p>{form.lat ? `Pin saved (${form.lat}, ${form.lng})` : "Optional. Helps people find you."}</p>
        </div>
        {formError && <Notice tone="error">{formError}</Notice>}
        <Button type="submit" loading={busy}>Create profile</Button>
      </form>
    </>
  );
}

export default function OrganizerProfile() {
  return (
    <RequireHost allowNoOrganizer>
      <Form />
    </RequireHost>
  );
}
