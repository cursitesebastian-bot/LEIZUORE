"use client";
import { useId, useRef, useState } from "react";
import { api } from "@/lib/host/api";
import { Button } from "./ui";
import styles from "./ImageUpload.module.css";

const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

/** Upload one image (cover, gallery or logo). Checks the file on the phone first to save mobile data. */
export default function ImageUpload({ label, kind, value, onChange, hint, round = false }) {
  const id = useId();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function pick(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!TYPES.includes(file.type)) return setError("Use a JPG, PNG or WebP image.");
    if (file.size > MAX_BYTES) return setError("That image is over 5 MB. Choose a smaller one.");
    setBusy(true);
    setError("");
    try {
      const { url } = await api.uploadImage(file, kind);
      onChange(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.wrap}>
      <span className={styles.label} id={`${id}-label`}>{label}</span>
      <div className={styles.row}>
        <div className={`${styles.preview} ${round ? styles.round : ""} ${kind === "cover" ? styles.cover : ""}`}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {value ? <img src={value} alt="" /> : <span aria-hidden="true">{busy ? "…" : "+"}</span>}
        </div>
        <div className={styles.actions}>
          <input ref={input} id={id} type="file" accept={TYPES.join(",")} onChange={pick} hidden />
          <Button variant="secondary" loading={busy} onClick={() => input.current?.click()} aria-describedby={`${id}-label`}>
            {value ? "Change" : "Choose image"}
          </Button>
          {value && !busy && <Button variant="quiet" onClick={() => onChange(null)}>Remove</Button>}
        </div>
      </div>
      {error ? <p className={styles.error} role="alert">{error}</p> : hint && <p className={styles.hint}>{hint}</p>}
    </div>
  );
}
