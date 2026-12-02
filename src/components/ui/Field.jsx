"use client";

import { useId } from "react";
import { cx } from "./cx";
import styles from "./Field.module.css";

/**
 * Label + control + hint + error, wired for screen readers (label for, aria-describedby, aria-invalid).
 * `children` is a function that receives the props to spread on the control:
 *
 *   <Field label="Phone" hint="98XXXXXXXX" error={errors.phone}>
 *     {(control) => <input {...control} type="tel" />}
 *   </Field>
 *
 * Most screens use Input, Select or Textarea below, which do this for you.
 * Props: label, hint (shown while there is no error), error (plain sentence), required, className.
 */
export function Field({ label, hint, error, required, className, children }) {
  const id = useId();
  const hintId = hint && !error ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const control = {
    id,
    "aria-describedby": [hintId, errorId].filter(Boolean).join(" ") || undefined,
    "aria-invalid": error ? true : undefined,
    required: required || undefined,
  };

  return (
    <div className={cx(styles.field, className)}>
      {label && (
        <label htmlFor={id} className={styles.label}>
          {label}
          {required && <span className={styles.required}> (required)</span>}
        </label>
      )}
      {children(control)}
      {hintId && (
        <p id={hintId} className={styles.hint}>
          {hint}
        </p>
      )}
      {errorId && (
        <p id={errorId} className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

/**
 * Text input. Extra props go to the <input> (type, value, onChange, inputMode, autoComplete, ...).
 * `prefix` shows fixed text before the value, e.g. "+977". Text is 16px so iOS does not zoom on focus.
 */
export function Input({ label, hint, error, prefix, required, className, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} required={required} className={className}>
      {(control) =>
        prefix ? (
          <div className={styles.group}>
            <span className={styles.prefix} aria-hidden="true">
              {prefix}
            </span>
            <input className={cx(styles.control, styles.withPrefix)} {...control} {...rest} />
          </div>
        ) : (
          <input className={styles.control} {...control} {...rest} />
        )
      }
    </Field>
  );
}

/** Native select (best on phones). Pass <option>s as children. */
export function Select({ label, hint, error, required, className, children, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} required={required} className={className}>
      {(control) => (
        <select className={cx(styles.control, styles.select)} {...control} {...rest}>
          {children}
        </select>
      )}
    </Field>
  );
}

export function Textarea({ label, hint, error, required, className, rows = 4, ...rest }) {
  return (
    <Field label={label} hint={hint} error={error} required={required} className={className}>
      {(control) => <textarea className={cx(styles.control, styles.textarea)} rows={rows} {...control} {...rest} />}
    </Field>
  );
}
