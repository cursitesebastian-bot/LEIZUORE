"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Input, Notice } from "@/components/ui";
import { ApiError, auth as authApi } from "@/lib/api";
import styles from "./LoginForm.module.css";

const RESEND_SECONDS = 30;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Nepali mobile -> the 10 digits ("98XXXXXXXX"), or null. Same rules as the API: 97/98 numbers, optional +977. */
export function normalizeNepalPhone(raw) {
  let digits = String(raw ?? "").replace(/[\s\-().]/g, "");
  for (const prefix of ["+977", "00977", "977"]) {
    if (digits.startsWith(prefix) && digits.length > prefix.length + 8) {
      digits = digits.slice(prefix.length);
      break;
    }
  }
  if (digits.length === 11 && digits.startsWith("0")) digits = digits.slice(1);
  return /^9[78]\d{8}$/.test(digits) ? digits : null;
}

function waitLabel(seconds) {
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function messageFor(error) {
  if (!(error instanceof ApiError)) return "Something went wrong. Please try again.";
  switch (error.code) {
    case "otp_expired":
      return "That code has expired. Send a new one.";
    case "otp_locked":
      return "Too many wrong codes. Send a new code and try again.";
    default:
      return error.message; // otp_invalid ("2 tries left"), rate_limited ("wait 8 min"), validation_error, network...
  }
}

/**
 * The sign-in form: phone first (email on request), then the 6-digit code. Used by the login modal,
 * the /login page and the RequireAuth prompt, so it holds no layout of its own.
 * Props: onSuccess(user) is called once the code is accepted.
 */
export default function LoginForm({ onSuccess }) {
  const [step, setStep] = useState("identify");
  const [channel, setChannel] = useState("phone");
  const [identifier, setIdentifier] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(null); // "sending" | "verifying"
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [remaining, setRemaining] = useState(0); // seconds until another code may be requested
  const codeRef = useRef(null);

  useEffect(() => {
    if (remaining <= 0) return undefined;
    const timer = setTimeout(() => setRemaining((seconds) => seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [remaining]);

  useEffect(() => {
    if (step === "code") codeRef.current?.focus();
  }, [step]);

  function fail(apiError, { lockResend = false, clearCode = false } = {}) {
    setError(messageFor(apiError));
    if (apiError instanceof ApiError) {
      if (apiError.code === "otp_expired" || apiError.code === "otp_locked") setRemaining(0);
      if (apiError.code === "rate_limited" && lockResend) setRemaining(Math.min(apiError.retryAfter ?? 60, 3600));
    }
    if (clearCode) setCode("");
  }

  async function requestCode(target, { lockResend }) {
    setBusy("sending");
    setError("");
    setNotice("");
    try {
      await authApi.requestOtp({ channel, identifier: target });
      return true;
    } catch (apiError) {
      fail(apiError, { lockResend });
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function sendCode(event) {
    event.preventDefault();
    if (busy) return;
    const target = channel === "phone" ? normalizeNepalPhone(identifier) : identifier.trim().toLowerCase();
    const valid = channel === "phone" ? Boolean(target) : EMAIL.test(target);
    if (!valid) {
      setError(channel === "phone" ? "Enter a Nepali mobile number like 98XXXXXXXX." : "Enter a valid email address.");
      return;
    }
    if (await requestCode(target, { lockResend: false })) {
      setSentTo(target);
      setCode("");
      setStep("code");
      setRemaining(RESEND_SECONDS);
    }
  }

  async function resend() {
    if (busy || remaining > 0) return;
    if (await requestCode(sentTo, { lockResend: true })) {
      setCode("");
      setNotice("New code sent.");
      setRemaining(RESEND_SECONDS);
      codeRef.current?.focus();
    }
  }

  async function verify(event) {
    event.preventDefault();
    if (busy) return;
    if (!/^\d{6}$/.test(code)) {
      setError("Enter the 6-digit code.");
      return;
    }
    setBusy("verifying");
    setError("");
    setNotice("");
    try {
      const result = await authApi.verifyOtp({ channel, identifier: sentTo, code, name: name.trim() || undefined });
      onSuccess?.(result.user);
    } catch (apiError) {
      // A rejected code is cleared so the next try starts fresh; a dropped connection keeps what was typed.
      fail(apiError, { lockResend: true, clearCode: apiError instanceof ApiError && apiError.status !== 0 });
      codeRef.current?.focus();
    } finally {
      setBusy(null);
    }
  }

  function switchChannel() {
    setChannel((current) => (current === "phone" ? "email" : "phone"));
    setIdentifier("");
    setError("");
  }

  function backToStart() {
    setStep("identify");
    setCode("");
    setError("");
    setNotice("");
    setRemaining(0);
  }

  if (step === "code") {
    return (
      <form className={styles.form} onSubmit={verify} noValidate>
        <p className={styles.sent}>
          We sent a 6-digit code to <strong>{channel === "phone" ? `+977 ${sentTo}` : sentTo}</strong>.{" "}
          <button type="button" className={styles.link} onClick={backToStart}>
            {channel === "phone" ? "Change number" : "Change email"}
          </button>
        </p>
        <Input
          ref={codeRef}
          label="6-digit code"
          value={code}
          onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          placeholder="000000"
          error={error}
          className={styles.codeField}
          data-autofocus
        />
        <Input
          label="Your name (optional)"
          hint="Shown to hosts on your booking. Only used if you're new here."
          value={name}
          onChange={(event) => setName(event.target.value)}
          autoComplete="name"
          maxLength={120}
        />
        {notice && <Notice tone="success">{notice}</Notice>}
        <Button type="submit" fullWidth loading={busy === "verifying"}>
          {busy === "verifying" ? "Checking…" : "Verify and continue"}
        </Button>
        <Button variant="quiet" fullWidth disabled={remaining > 0} loading={busy === "sending"} onClick={resend}>
          {remaining > 0 ? `Resend code in ${waitLabel(remaining)}` : "Resend code"}
        </Button>
      </form>
    );
  }

  return (
    <form className={styles.form} onSubmit={sendCode} noValidate>
      {channel === "phone" ? (
        <Input
          key="phone"
          label="Mobile number"
          type="tel"
          prefix="+977"
          value={identifier}
          onChange={(event) => setIdentifier(event.target.value)}
          inputMode="numeric"
          autoComplete="tel-national"
          placeholder="98XXXXXXXX"
          hint="We'll text you a 6-digit code. No password needed."
          error={error}
          data-autofocus
        />
      ) : (
        <Input
          key="email"
          label="Email"
          type="email"
          value={identifier}
          onChange={(event) => setIdentifier(event.target.value)}
          autoComplete="email"
          placeholder="you@example.com"
          hint="We'll email you a 6-digit code. No password needed."
          error={error}
          data-autofocus
        />
      )}
      <Button type="submit" fullWidth loading={busy === "sending"}>
        {busy === "sending" ? "Sending code…" : "Send code"}
      </Button>
      <Button variant="quiet" fullWidth onClick={switchChannel}>
        {channel === "phone" ? "Use email instead" : "Use phone instead"}
      </Button>
    </form>
  );
}
