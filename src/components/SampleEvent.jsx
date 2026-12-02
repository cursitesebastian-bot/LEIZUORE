"use client";

import Link from "next/link";
import { sampleEvents } from "@/data/sampleEvents";
import { formatPriceFrom, formatWhen } from "@/lib/format";
import styles from "./EventsDiscovery.module.css";

export default function SampleEvent({ slug, currentTime }) {
  const event = sampleEvents(new Date(currentTime)).find((item) => item.slug === slug);
  if (!event) return <div className={styles.page}><h1>Sample event not found</h1><Link href="/events">Back to events</Link></div>;
  return (
    <div className={styles.page}>
      <Link href="/events" className={styles.back}> Back</Link>
      <div className={styles.sampleDetail}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={event.cover_image_url} alt="" />
        <div>
          <p className={styles.eyebrow}>Sample event · Preview only</p>
          <h1>{event.title}</h1>
          <p>{formatWhen(event.starts_at)}</p>
          <p>{event.venue_name}, {event.city}</p>
          <p>{formatPriceFrom(event)}</p>
          <Link className={styles.whiteButton} href="/events">Explore events</Link>
        </div>
      </div>
    </div>
  );
}
