import { cx } from "./cx";
import styles from "./Skeleton.module.css";

/**
 * Loading placeholders. They are decorative (aria-hidden): put aria-busy="true" on the region that is
 * loading, or a <Spinner label="Loading events" /> somewhere visible, so screen readers hear it once.
 *
 *  <Skeleton width="60%" height={16} />          one pulsing block (width/height: px number or css string)
 *  <SkeletonCard />                              image block + three lines (use for grids)
 *  <SkeletonRow />                               thumbnail + two lines (use for lists)
 */
export default function Skeleton({ width = "100%", height = 16, radius = 10, className, style }) {
  const size = (value) => (typeof value === "number" ? `${value}px` : value);
  return (
    <span
      className={cx(styles.block, className)}
      style={{ width: size(width), height: size(height), borderRadius: size(radius), ...style }}
      aria-hidden="true"
    />
  );
}

/** @param {{ratio?: string, lines?: number, className?: string}} props  ratio is the image aspect, e.g. "4 / 3" or "2 / 3" */
export function SkeletonCard({ ratio = "4 / 3", lines = 3, className }) {
  return (
    <div className={cx(styles.card, className)} aria-hidden="true">
      <span className={cx(styles.block, styles.image)} style={{ aspectRatio: ratio }} />
      <div className={styles.lines}>
        {Array.from({ length: lines }, (_, index) => (
          <Skeleton key={index} height={index === 0 ? 18 : 12} width={index === 0 ? "78%" : index === 1 ? "56%" : "40%"} />
        ))}
      </div>
    </div>
  );
}

export function SkeletonRow({ className }) {
  return (
    <div className={cx(styles.row, className)} aria-hidden="true">
      <span className={cx(styles.block, styles.thumb)} />
      <div className={styles.lines}>
        <Skeleton height={16} width="70%" />
        <Skeleton height={12} width="50%" />
      </div>
    </div>
  );
}
