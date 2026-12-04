import Link from "next/link";
import BrandMark from "./BrandMark";
import { CATEGORIES } from "@/lib/categories";
import styles from "./Footer.module.css";

export default function Footer() {
  return (
    <footer className={styles.footer}>
      <div className={styles.inner}>
        <div className={styles.brand}>
          <Link href="/" className={styles.logo} aria-label="ZOURE home">
            <BrandMark size={22} />
            <span>ZOURE</span>
          </Link>
          <p className={styles.about}>
            Events, activities, fitness, shows and places to eat across Nepal, starting in the Kathmandu Valley. Prices
            are in NPR and times are in Nepal time.
          </p>
        </div>

        <div className={styles.group}>
          <h2 className={styles.heading}>Help</h2>
          <p className={styles.about}>Support information coming soon.</p>
        </div>
        <nav className={styles.group} aria-label="Quick links">
          <h2 className={styles.heading}>Quick links</h2>
          <ul className={styles.list}>
            {CATEGORIES.map((category) => (
              <li key={category.id}>
                <Link href={category.href} className={styles.link}>
                  {category.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <nav className={styles.group} aria-label="Useful links">
          <h2 className={styles.heading}>Useful links</h2>
          <ul className={styles.list}>
            <li><Link href="/host" target="_blank" rel="noopener" className={styles.link}>Host your event</Link></li>
            <li><Link href="/search" className={styles.link}>Search</Link></li>
            <li><Link href="/account/tickets" className={styles.link}>My tickets</Link></li>
          </ul>
        </nav>
        <div className={styles.group}>
          <h2 className={styles.heading}>Download app</h2>
          <p className={styles.about}>The ZOURE app is coming soon.</p>
          <p className={styles.coming}>App Store · Google Play</p>
        </div>
      </div>
    </footer>
  );
}
