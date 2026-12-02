import Skeleton from "@/components/ui/Skeleton";
import { cx } from "@/components/ui/cx";
import styles from "./ListingCard.module.css";

/**
 * Loading twin of ListingCard (same size, so the page does not jump). Same `variant` values.
 * Mark the list that holds them with aria-busy="true".
 */
export default function ListingCardSkeleton({ variant = "standard", className }) {
  if (variant === "poster") {
    return (
      <div className={cx(styles.card, styles.poster, styles.skeleton, className)} aria-hidden="true">
        <Skeleton width="100%" height="100%" radius={0} className={styles.posterCover} />
        <div className={styles.posterBody}>
          <Skeleton height={20} width="70%" />
          <Skeleton height={12} width="50%" />
          <Skeleton height={12} width="40%" />
        </div>
      </div>
    );
  }

  if (variant === "row") {
    return (
      <div className={cx(styles.card, styles.row, styles.skeleton, className)} aria-hidden="true">
        <Skeleton width={76} height={76} radius={14} />
        <div className={styles.rowBody}>
          <Skeleton height={16} width="70%" />
          <Skeleton height={12} width="45%" />
          <Skeleton height={12} width="55%" />
        </div>
      </div>
    );
  }

  const isPlace = variant === "place";
  return (
    <div className={cx(styles.card, isPlace ? styles.placeCard : styles.standard, styles.skeleton, className)} aria-hidden="true">
      <Skeleton width="100%" height="auto" radius={0} style={{ aspectRatio: isPlace ? "16 / 10" : "4 / 3" }} />
      <div className={styles.body}>
        <Skeleton height={18} width="78%" />
        <Skeleton height={12} width="52%" />
        <Skeleton height={12} width="64%" />
        {isPlace ? <Skeleton height={36} width={132} radius={999} style={{ marginTop: 10 }} /> : <Skeleton height={14} width="38%" style={{ marginTop: 6 }} />}
      </div>
    </div>
  );
}
