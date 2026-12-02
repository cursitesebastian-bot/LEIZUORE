import { cx } from "./cx";
import styles from "./EmptyState.module.css";

/**
 * "Nothing here yet", in plain words, with the next step. Never use it only because a location is missing.
 * Props: title, text, action (a Button or link), icon (an element shown above the title), className.
 */
export default function EmptyState({ title, text, action, icon, className, headingLevel: Heading = "h2" }) {
  return (
    <div className={cx(styles.state, className)}>
      {icon && <div className={styles.icon}>{icon}</div>}
      <Heading className={styles.title}>{title}</Heading>
      {text && <p className={styles.text}>{text}</p>}
      {action && <div className={styles.action}>{action}</div>}
    </div>
  );
}
