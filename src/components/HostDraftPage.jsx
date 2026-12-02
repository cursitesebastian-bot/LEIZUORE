"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { host, listings } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { RequireHost } from "@/components/auth/guards";
import styles from "./ListingDetailPage.module.css";

function CreateDraft({ hostId }) {
  const { memberships } = useAuth();
  const router = useRouter();
  const [schema, setSchema] = useState(null);
  const [category, setCategory] = useState("events");
  const [subtype, setSubtype] = useState("");
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const owner = hostId ? memberships.find((m) => m.host_id === hostId && m.role === "owner") : memberships.find((m) => m.role === "owner");
  useEffect(() => { const c = new AbortController(); listings.schema({ signal: c.signal }).then(setSchema).catch((e) => { if (!c.signal.aborted) setError(e.message); }); return () => c.abort(); }, []);
  async function create(e) {
    e.preventDefault(); if (!owner || busy) return; setBusy(true); setError("");
    try { const draft = await host.createListing(owner.host_id, { category, subtype: subtype || undefined, title }); router.push(`/host/listings/${draft.id}`); }
    catch (e) { setError(e.message); setBusy(false); }
  }
  if (!owner) return <p>Only a host owner can create listings.</p>;
  const types = schema?.categories?.find((c) => c.id === category)?.subtypes || [];
  return <div className={styles.page}><h1>Start a listing</h1><p>This creates a private draft.</p><form className={styles.booking} onSubmit={create}>
    <label>Category<select value={category} onChange={(e) => { setCategory(e.target.value); setSubtype(""); }}><option value="events">Events</option><option value="activities">Activities</option><option value="fitness">Fitness</option><option value="shows">Shows</option><option value="bites">Bites</option></select></label>
    <label>Type<select required={category === "bites"} value={subtype} onChange={(e) => setSubtype(e.target.value)}><option value="">{category === "bites" ? "Choose a type" : "Choose later"}</option>{types.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}</select></label>
    <label>Title<input value={title} maxLength={160} onChange={(e) => setTitle(e.target.value)} /></label>
    {error && <p role="alert">{error}</p>}<button className={styles.primary} disabled={busy || !schema}>{busy ? "Creating…" : "Create draft"}</button>
  </form></div>;
}

function EditDraft({ id }) {
  const [data, setData] = useState(null);
  const [patch, setPatch] = useState({});
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [schema, setSchema] = useState(null);
  const [schemaError, setSchemaError] = useState("");
  const [uploading, setUploading] = useState(false);
  useEffect(() => { const c = new AbortController(); host.getListing(id, { signal: c.signal }).then(setData).catch((e) => { if (!c.signal.aborted) setError(e.message); }); return () => c.abort(); }, [id, reload]);
  useEffect(() => {
    if (data?.category !== "bites") return;
    const c = new AbortController();
    listings.schema({ signal: c.signal }).then(setSchema).catch((e) => { if (!c.signal.aborted) setSchemaError(e.message); });
    return () => c.abort();
  }, [data?.category, reload]);
  function update(key, value) { setSaved(false); setPatch((old) => ({ ...old, [key]: value })); }
  function updateAttribute(key, value) {
    setSaved(false);
    setPatch((old) => ({ ...old, attributes: { ...(old.attributes ?? data.attributes), [key]: value } }));
  }
  async function uploadImage(e, kind) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 5 * 1024 * 1024) {
      setError("Choose a JPG, PNG or WebP image under 5 MB.");
      return;
    }
    setUploading(true); setError("");
    try {
      const result = await host.uploadImage(file, kind);
      if (!result.url) throw new Error("The upload did not return an image URL.");
      if (kind === "cover") update("cover_image_url", result.url);
      else {
        setSaved(false);
        setPatch((old) => {
          const attrs = old.attributes ?? data.attributes;
          return { ...old, attributes: { ...attrs, menu_images: [...(attrs.menu_images ?? []), result.url] } };
        });
      }
    } catch (e) { setError(e.message || "Image upload failed."); }
    finally { setUploading(false); }
  }
  async function save(e) {
    e.preventDefault(); if (busy || !Object.keys(patch).length) return; setBusy(true); setError("");
    try { const result = await host.updateListing(id, patch); setData(result); setPatch({}); setSaved(true); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  if (!data) return <div className={styles.page}>{error ? <div role="alert"><p>{error}</p><button onClick={() => { setError(""); setReload((n) => n + 1); }}>Try again</button></div> : <p aria-busy="true">Loading draft…</p>}</div>;
  const attributes = patch.attributes ?? data.attributes ?? {};
  const subtypeSpec = schema?.categories?.find((item) => item.id === "bites")?.subtypes?.find((item) => item.id === data.subtype);
  const cuisineField = subtypeSpec?.fields?.find((field) => field.key === "cuisines");
  const priceField = subtypeSpec?.fields?.find((field) => field.key === "price_range");
  const menuField = subtypeSpec?.fields?.find((field) => field.key === "menu_images");
  return <div className={styles.page}><h1>Edit listing</h1><p>Status: {data.status.replace("_", " ")}</p><p>Schedule, table availability and publishing are not connected in this form yet.</p><form className={styles.booking} onSubmit={save}><fieldset className={styles.formFields} disabled={busy || uploading}>
    <label>Title<input value={patch.title ?? data.title ?? ""} onChange={(e) => update("title", e.target.value)} maxLength={160} /></label>
    <label>Description<textarea value={patch.description ?? data.description ?? ""} onChange={(e) => update("description", e.target.value)} rows={6} /></label>
    <label>Venue<input value={patch.venue_name ?? data.venue_name ?? ""} onChange={(e) => update("venue_name", e.target.value)} /></label>
    <label>Address<input value={patch.address ?? data.address ?? ""} onChange={(e) => update("address", e.target.value)} /></label>
    <label>Area<input value={patch.area ?? data.area ?? ""} onChange={(e) => update("area", e.target.value)} /></label>
    {data.category === "bites" && <>
      <label>Latitude<input type="number" step="any" min="-90" max="90" value={patch.lat === null ? "" : patch.lat ?? data.lat ?? ""} onChange={(e) => update("lat", e.target.value === "" ? null : Number(e.target.value))} /></label>
      <label>Longitude<input type="number" step="any" min="-180" max="180" value={patch.lng === null ? "" : patch.lng ?? data.lng ?? ""} onChange={(e) => update("lng", e.target.value === "" ? null : Number(e.target.value))} /></label>
      <p className={styles.muted}>Enter both coordinates so guests can find your place nearby.</p>
      {schemaError && <p role="alert">Couldn&apos;t load restaurant fields: {schemaError} <button type="button" onClick={() => { setSchemaError(""); setReload((n) => n + 1); }}>Try again</button></p>}
      {!schema && !schemaError && <p aria-busy="true">Loading restaurant fields…</p>}
      {schema && !subtypeSpec && <p role="alert">This draft has no restaurant type. Create a new Bites draft and choose a type to add restaurant details.</p>}
      {cuisineField && <fieldset className={styles.fieldset}><legend>{cuisineField.label}</legend>{cuisineField.options.map((option) => <label key={option.value} className={styles.checkLabel}><input type="checkbox" checked={(attributes.cuisines ?? []).includes(option.value)} onChange={(e) => updateAttribute("cuisines", e.target.checked ? [...(attributes.cuisines ?? []), option.value] : (attributes.cuisines ?? []).filter((value) => value !== option.value))} />{option.label}</label>)}</fieldset>}
      {priceField && <label>Price range<select value={attributes.price_range ?? ""} onChange={(e) => updateAttribute("price_range", e.target.value)}><option value="">Choose a range</option>{priceField.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>}
      {subtypeSpec?.fields?.some((field) => field.key === "offers") && <label>Offers or specials (one per line)<textarea rows={3} value={(attributes.offers ?? []).join("\n")} onChange={(e) => updateAttribute("offers", e.target.value.split("\n"))} /></label>}
      <label>Cover image<input type="file" accept="image/jpeg,image/png,image/webp" disabled={uploading} onChange={(e) => uploadImage(e, "cover")} /></label>
      {(patch.cover_image_url ?? data.cover_image_url) && <p>{patch.cover_image_url ? "Cover image selected. Save to apply." : "Cover image on file."}</p>}
      {menuField && <><label>Menu photo<input type="file" accept="image/jpeg,image/png,image/webp" disabled={uploading} onChange={(e) => uploadImage(e, "menu")} /></label>
        {(attributes.menu_images ?? []).map((url, index) => <p key={`${url}-${index}`}>Menu photo {index + 1} <button type="button" onClick={() => updateAttribute("menu_images", attributes.menu_images.filter((_, i) => i !== index))}>Remove</button></p>)}</>}
      {uploading && <p aria-busy="true">Uploading image…</p>}
    </>}
    {error && <p role="alert">{error}</p>}{saved && <p role="status">Changes saved.</p>}<button className={styles.primary} disabled={busy || uploading || !Object.keys(patch).length}>{busy ? "Saving…" : "Save changes"}</button>
  </fieldset></form></div>;
}
export default function HostDraftPage({ id, hostId }) { return <RequireHost owner>{id ? <EditDraft id={id} /> : <CreateDraft hostId={hostId} />}</RequireHost>; }
