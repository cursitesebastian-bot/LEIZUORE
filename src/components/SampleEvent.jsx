"use client";

import Link from "next/link";
import { sampleEvents } from "@/data/sampleEvents";
import { sampleActivities } from "@/data/sampleActivities";
import { sampleFitness } from "@/data/sampleFitness";
import { formatPriceFrom, formatWhen } from "@/lib/format";
import styles from "./EventsDiscovery.module.css";

export default function SampleEvent({ slug, currentTime, variant = "events" }) {
  const back = `/${variant === "shows" ? "shows" : variant}`;
  const list =
    variant === "activities"
      ? sampleActivities()
      : variant === "fitness"
        ? sampleFitness()
        : sampleEvents(new Date(currentTime));
  const event = list.find((item) => item.slug === slug);
  if (!event) return <div className={styles.page}><h1>Sample not found</h1><Link href={back}>Go back</Link></div>;
  return (
    <div className={styles.page}>
      <Link href={back} className={styles.back}> Back</Link>
      <div className={styles.sampleDetail}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={event.cover_image_url} alt="" />
        <div>
          <p className={styles.eyebrow}>Sample {variant === "events" || variant === "shows" ? "show" : "listing"} · Preview only</p>
          <h1>{event.title}</h1>
          {event.starts_at && <p>{formatWhen(event.starts_at)}</p>}
          <p>{event.venue_name}, {event.city}</p>
          <p>{formatPriceFrom(event)}</p>
          <Link className={styles.whiteButton} href={back}>Back</Link>
        </div>
      </div>
    </div>
  );
}
