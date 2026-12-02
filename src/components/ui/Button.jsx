import Link from "next/link";
import { cx } from "./cx";
import Spinner from "./Spinner";
import styles from "./Button.module.css";

const EXTERNAL = /^(https?:)?\/\/|^(mailto|tel):/i;

/**
 * Pill button, or a link when `href` is set (next/link for app paths, <a> for external urls).
 *
 * Props:
 *  - variant: "primary" (white) | "secondary" (outlined) | "quiet" (text) | "danger"
 *  - size: "md" (44px, default) | "sm" (36px, hit area is still 44px)
 *  - loading: shows a spinner, ignores clicks and sets aria-busy (the button keeps focus)
 *  - fullWidth, href, className, disabled (buttons only), type (default "button"), plus any button/link props
 * Use one primary button per screen.
 */
export default function Button({
  variant = "primary",
  size = "md",
  loading = false,
  fullWidth = false,
  href,
  className,
  children,
  disabled,
  type = "button",
  onClick,
  ...rest
}) {
  const classes = cx(
    styles.button,
    styles[variant],
    size === "sm" && styles.small,
    fullWidth && styles.full,
    loading && styles.loading,
    className,
  );
  const content = (
    <>
      {loading && <Spinner size={16} />}
      {children}
    </>
  );

  if (href !== undefined) {
    if (EXTERNAL.test(href)) {
      const newTab = rest.target === "_blank";
      return (
        <a href={href} className={classes} rel={newTab ? "noopener noreferrer" : undefined} onClick={onClick} {...rest}>
          {content}
        </a>
      );
    }
    return (
      <Link href={href} className={classes} onClick={onClick} {...rest}>
        {content}
      </Link>
    );
  }

  return (
    <button
      type={type}
      className={classes}
      disabled={disabled}
      aria-busy={loading || undefined}
      aria-disabled={loading || undefined}
      onClick={loading ? (event) => event.preventDefault() : onClick}
      {...rest}
    >
      {content}
    </button>
  );
}
