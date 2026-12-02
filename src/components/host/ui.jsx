"use client";
import Link from "next/link";
import { useId } from "react";
import { STATUS_LABELS } from "@/lib/host/format";
import styles from "./ui.module.css";

export function Button({ variant = "primary", loading = false, href, className = "", children, disabled, ...rest }) {
  const cls = `${styles.btn} ${styles[variant]} ${className}`;
  if (href) {
    return (
      <Link href={href} className={cls} {...rest}>
        {children}
      </Link>
    );
  }
  return (
    <button type="button" className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading ? "Please wait…" : children}
    </button>
  );
}

export function PageHeader({ title, text, actions, highlight }) {
  return (
    <header className={styles.pageHeader}>
      <div>
        <h1>
          {title} {highlight && <span className={styles.accent}>{highlight}</span>}
        </h1>
        {text && <p className={styles.muted}>{text}</p>}
      </div>
      {actions && <div className={styles.headerActions}>{actions}</div>}
    </header>
  );
}

export function Field({ label, hint, error, multiline, as, children, inputClassName = "", ...input }) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-err`].filter(Boolean).join(" ") || undefined;
  const props = { id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined, ...input, className: `${styles.input} ${inputClassName}` };
  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      {as === "select" ? <select {...props}>{children}</select> : multiline ? <textarea rows={4} {...props} /> : <input {...props} />}
      {hint && !error && <p id={`${id}-hint`} className={styles.hint}>{hint}</p>}
      {error && <p id={`${id}-err`} className={styles.error} role="alert">{error}</p>}
    </div>
  );
}

/** Single-choice pills (type, category, free/paid). */
export function Segmented({ label, options, value, onChange }) {
  return (
    <fieldset className={styles.segmented}>
      <legend>{label}</legend>
      <div>
        {options.map((o) => (
          <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function StatusChip({ status }) {
  return <span className={`${styles.chip} ${styles[`chip_${status}`]}`}>{STATUS_LABELS[status] ?? status}</span>;
}

export function Notice({ tone = "info", children }) {
  return (
    <p className={`${styles.notice} ${styles[`notice_${tone}`]}`} role={tone === "error" ? "alert" : "status"}>
      {children}
    </p>
  );
}

export function EmptyState({ title, text, action }) {
  return (
    <div className={styles.state}>
      <h2>{title}</h2>
      {text && <p className={styles.muted}>{text}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className={styles.state} role="alert">
      <h2>{error?.status === 0 ? "You seem to be offline" : "Something went wrong"}</h2>
      <p className={styles.muted}>{error?.message ?? "Please try again."}</p>
      {onRetry && <Button variant="secondary" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Skeleton({ lines = 3, label = "Loading" }) {
  return (
    <div className={styles.skeleton} role="status" aria-label={label}>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} style={{ width: `${100 - i * 12}%` }} />
      ))}
    </div>
  );
}

/** Shared loading / error / empty switch used by list-style screens. */
export function AsyncView({ state, empty, skeleton, children }) {
  if (state.loading && !state.data) return skeleton ?? <Skeleton lines={4} />;
  if (state.error && !state.data) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (empty) return empty;
  return children;
}
