import { cx } from "./cx";
import { CheckIcon, InfoIcon, WarnIcon } from "./icons";
import styles from "./Notice.module.css";

const ICONS = { info: InfoIcon, success: CheckIcon, warn: WarnIcon, error: WarnIcon };

/**
 * An inline message. Colour is never the only signal: every tone has an icon and its text.
 * Props: tone ("info" default | "success" | "warn" | "error"), title (bold first line), action (a Button),
 * className. "error" is announced at once (role="alert"), the others politely (role="status").
 */
export default function Notice({ tone = "info", title, action, className, children, ...rest }) {
  const Icon = ICONS[tone] ?? InfoIcon;
  return (
    <div className={cx(styles.notice, styles[tone], className)} role={tone === "error" ? "alert" : "status"} {...rest}>
      <Icon size={18} className={styles.icon} />
      <div className={styles.text}>
        {title && <p className={styles.title}>{title}</p>}
        {children && <div className={styles.body}>{children}</div>}
      </div>
      {action && <div className={styles.action}>{action}</div>}
    </div>
  );
}
