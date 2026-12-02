import { cx } from "./cx";
import styles from "./Card.module.css";

/**
 * The surface every block sits on: 22px radius, quiet border, 4% white fill, soft shadow.
 * Props: as ("div" | "article" | "section" | "li" ...), padding ("md" default | "lg" | "none"),
 * interactive (2px lift and a stronger border on hover, for cards that are links), className.
 */
export default function Card({ as: Tag = "div", padding = "md", interactive = false, className, children, ...rest }) {
  return (
    <Tag className={cx(styles.card, styles[`pad_${padding}`], interactive && styles.interactive, className)} {...rest}>
      {children}
    </Tag>
  );
}
