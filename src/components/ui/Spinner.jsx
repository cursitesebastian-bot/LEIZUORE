import { cx } from "./cx";
import styles from "./Spinner.module.css";

/**
 * Small loading ring. With `label` it announces itself (role="status"); without it, it is decorative.
 * Props: size (px, default 20), label (screen reader text), className.
 */
export default function Spinner({ size = 20, label, className }) {
  return (
    <span className={cx(styles.spinner, className)} role={label ? "status" : undefined} aria-hidden={label ? undefined : "true"}>
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={styles.ring} aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2.6" />
        <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />
      </svg>
      {label && <span className="z-sr-only">{label}</span>}
    </span>
  );
}
