"use client";

import { HeartIcon } from "@/components/ui/icons";
import { cx } from "@/components/ui/cx";
import { useSaved } from "./SavedProvider";
import styles from "./SaveButton.module.css";

/**
 * The heart. Optimistic: it fills at once and goes back if the API says no. Signed out, it opens the login
 * modal and saves once the visitor is in. Place it over a card's image (position: absolute) or in a row.
 * Props: listingId (required), title (names it for screen readers), className.
 */
export default function SaveButton({ listingId, title, className }) {
  const { isSaved, toggle } = useSaved();
  const saved = isSaved(listingId);

  return (
    <button
      type="button"
      className={cx(styles.save, saved && styles.saved, className)}
      aria-pressed={saved}
      aria-label={title ? `Save ${title}` : "Save"}
      onClick={(event) => {
        event.stopPropagation();
        toggle(listingId);
      }}
    >
      <span className={styles.disc}>
        <HeartIcon size={19} filled={saved} />
      </span>
    </button>
  );
}
