import { Suspense } from "react";
import Link from "next/link";
import AccountMenu from "./AccountMenu";
import BrandMark from "./BrandMark";
import LocationPicker from "./LocationPicker";
import ActiveNavLinks, { NavLinks } from "./NavLinks";
import { HeartIcon, SearchIcon } from "./ui/icons";
import styles from "./Navbar.module.css";

/**
 * The sticky site header: a 40px bar (brand, five category links, location, search, saved, quiet "Host
 * your event", account) and, on phones, a scrollable row of the five categories under it.
 * Server component; only the pieces that need the browser are client components.
 */
export default function Navbar() {
  return (
    <header className={styles.header}>
      <div className={styles.bar}>
        <div className={styles.inner}>
          <Link href="/" className={styles.brand} aria-label="ZOURE home">
            <BrandMark size={24} />
            <span className={styles.wordmark}>ZOURE</span>
          </Link>

          <div className={styles.barLinks}>
            <Suspense fallback={<NavLinks variant="bar" />}>
              <ActiveNavLinks variant="bar" />
            </Suspense>
          </div>

          <div className={styles.actions}>
            <LocationPicker />
            <Link href="/search" className={styles.iconButton} aria-label="Search">
              <SearchIcon size={20} />
            </Link>
            <Link href="/account/saved" className={styles.iconButton} aria-label="Saved">
              <HeartIcon size={20} />
            </Link>
            <AccountMenu />
          </div>
        </div>
      </div>

      <div className={styles.rowWrap}>
        <Suspense fallback={<NavLinks variant="row" />}>
          <ActiveNavLinks variant="row" />
        </Suspense>
      </div>
    </header>
  );
}
