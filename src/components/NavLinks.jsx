"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui/cx";
import { CATEGORIES } from "@/lib/categories";
import styles from "./Navbar.module.css";

function isActive(pathname, href) {
  return pathname === href || Boolean(pathname?.startsWith(`${href}/`));
}

/**
 * The five category links. `variant="bar"` sits inside the 40px bar (desktop), `variant="row"` is the
 * scrollable second row on phones. `pathname` is optional: without it nothing is marked active (the
 * Suspense fallback and the static shell use that).
 */
export function NavLinks({ variant = "bar", pathname = null, navRef }) {
  const row = variant === "row";
  return (
    <nav ref={navRef} className={row ? styles.rowNav : styles.barNav} aria-label={row ? "Categories" : "Primary"}>
      {CATEGORIES.map((category) => {
        const active = isActive(pathname, category.href);
        return (
          <Link
            key={category.id}
            href={category.href}
            className={cx(row ? styles.rowLink : styles.barLink, active && styles.active)}
            aria-current={active ? "page" : undefined}
          >
            {category.label}
          </Link>
        );
      })}
    </nav>
  );
}

/**
 * NavLinks that know the current route. usePathname can suspend under Cache Components (any page with a
 * dynamic segment, e.g. /events/[slug]), so render this inside <Suspense fallback={<NavLinks />}>.
 */
export default function ActiveNavLinks({ variant }) {
  const pathname = usePathname();
  const navRef = useRef(null);

  useEffect(() => {
    if (variant !== "row") return;
    navRef.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [pathname, variant]);

  return <NavLinks variant={variant} pathname={pathname} navRef={navRef} />;
}
