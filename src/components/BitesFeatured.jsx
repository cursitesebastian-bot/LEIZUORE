import Link from "next/link";
import styles from "./BitesFeatured.module.css";

/* Listing images are already resized by the API. */
/* eslint-disable @next/next/no-img-element */
export default function BitesFeatured({ state, onRetry }) {
  if (state.status === "loading") return <div className={styles.skeleton} aria-label="Loading featured places" aria-busy="true" />;
  if (state.status === "error") return <div className={styles.message} role="alert"><p>Couldn&apos;t load featured places. {state.error}</p><button type="button" onClick={onRetry}>Try again</button></div>;
  if (!state.items.length) return null;

  return <section className={styles.section} aria-label="Featured places">
    <div className={styles.rail}>
      {state.items.map((item, index) => <Link className={styles.feature} href={`/bites/${item.slug}`} key={item.id}>
        <div className={styles.copy}>
          <span className={styles.kicker}>Discover Bites</span>
          <h2>{item.title}</h2>
          <p>{item.highlights?.cuisines?.join(" · ") || "A place to eat and get together"}</p>
          <p>{[item.venue_name, item.area].filter(Boolean).join(", ")}</p>
          <span className={styles.action}>Explore place <span aria-hidden="true">→</span></span>
        </div>
        <div className={styles.image}>
          {item.cover_image_url ? <img src={item.cover_image_url} alt="" loading={index === 0 ? "eager" : "lazy"} /> : <span aria-hidden="true">{item.title?.slice(0, 1)}</span>}
        </div>
      </Link>)}
    </div>
    {state.items.length > 1 && <p className={styles.hint}>Swipe to explore more places</p>}
  </section>;
}
