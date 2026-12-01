import { Suspense } from "react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { bitesPreview } from "@/data/bitesPreview";
import styles from "@/components/ListingDetailPage.module.css";

async function SampleRestaurant({ params }) {
  if (process.env.NODE_ENV !== "development") notFound();
  const { slug } = await params;
  const place = bitesPreview.find((item) => item.slug === slug);
  if (!place) notFound();
  return <div className={styles.page}>
    <Link className={styles.back} href="/bites/preview">← Back to sample places</Link>
    <p role="note">Sample preview: this restaurant, host, menu and prices are fictional. No bookings are made.</p>
    <div className={styles.columns}><div>
      <div className={styles.cover}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={place.cover_image_url} alt="" />
      </div>
      <p className={styles.eyebrow}>Sample {place.subtype}</p><h1>{place.title}</h1>
      <p className={styles.muted}>Hosted by {place.host.name}</p>
      <p>{place.highlights.cuisines.join(" · ")}</p>
      <p>{place.venue_name}, {place.area} · Example location</p>
      <section><h2>About</h2><p>{place.description}</p></section>
      <section><h2>Opening hours</h2><p>{place.hours}</p></section>
      <section><h2>Example menu</h2><ul>{place.menu.map((entry) => <li key={entry}>{entry}</li>)}</ul></section>
    </div><aside className={styles.booking}>
      <h2>Book a table</h2>
      <p>This is a preview of restaurant details. Table bookings are disabled for sample places.</p>
      <button className={styles.primary} type="button" disabled>Booking unavailable in preview</button>
    </aside></div>
  </div>;
}

export default function Page({ params }) {
  return <Suspense fallback={<div className={styles.page} aria-busy="true">Loading sample…</div>}><SampleRestaurant params={params} /></Suspense>;
}
