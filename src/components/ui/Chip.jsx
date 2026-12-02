import Link from "next/link";
import { cx } from "./cx";
import styles from "./Chip.module.css";

/**
 * A filter / choice pill.
 *  - Button: <Chip selected={on} onClick={toggle}>Free</Chip> renders aria-pressed.
 *  - Link:   <Chip href="/events?when=today" selected={active}>Today</Chip> renders aria-current="page" when selected.
 * Props: selected, count (small number after the label), href, className, plus any button/link props.
 * Keep a group in a wrapper with role="group" and an aria-label.
 */
export default function Chip({ selected = false, count, href, className, children, type = "button", ...rest }) {
  const classes = cx(styles.chip, selected && styles.selected, className);
  const content = (
    <>
      {children}
      {count !== undefined && count !== null && <span className={styles.count}>{count}</span>}
    </>
  );

  if (href !== undefined) {
    return (
      <Link href={href} className={classes} aria-current={selected ? "page" : undefined} {...rest}>
        {content}
      </Link>
    );
  }
  return (
    <button type={type} className={classes} aria-pressed={selected} {...rest}>
      {content}
    </button>
  );
}
