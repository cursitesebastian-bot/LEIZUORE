"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import * as authApi from "@/lib/api/auth";
import { Button, Field, Notice } from "./ui";
import { useAuth } from "@/components/auth/AuthProvider";
import styles from "./SignIn.module.css";

const RESEND_SECONDS = 30;
// Development only: the seeded demo host (backend/scripts/seed.py) and the dev OTP code.
const DEMO_EMAIL = "demo-host@zoure.example";
const DEMO_CODE = "123456";

function nextPage(user) {
  const memberships = user?.memberships ?? [];
  if (memberships.some((m) => m.role === "owner")) return "/host/dashboard";
  return memberships.length ? "/host/scan" : "/host/onboarding";
}

export default function SignIn() {
  const router = useRouter();
  const { status, user, refreshUser } = useAuth();
  const [channel, setChannel] = useState("phone");
  const [identifier, setIdentifier] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState("identify"); // identify -> code
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [wait, setWait] = useState(0);

  // Already signed in: go straight on.
  useEffect(() => {
    if (status === "ready" && user) router.replace(nextPage(user));
  }, [status, user, router]);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function sendCode(e) {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      await authApi.requestOtp({ channel, identifier: identifier.trim() });
      setStep("code");
      setCode("");
      setWait(RESEND_SECONDS);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function verify(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await authApi.verifyOtp({ channel, identifier: identifier.trim(), code });
      router.replace(nextPage(await refreshUser()));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  async function demoSignIn() {
    setBusy(true);
    setError("");
    try {
      const demo = { channel: "email", identifier: DEMO_EMAIL };
      await authApi.requestOtp(demo);
      await authApi.verifyOtp({ ...demo, code: DEMO_CODE });
      router.replace(nextPage(await refreshUser()));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  const isPhone = channel === "phone";

  return (
    <section className={styles.wrap} aria-labelledby="signin-title">
      <h1 id="signin-title">
        Host your <span className={styles.accent}>event</span>
      </h1>
      <p className={styles.lead}>
        {step === "identify"
          ? "Sign in to list your event. It's free to start."
          : `We sent a 6-digit code to ${identifier}. It works for 5 minutes.`}
      </p>

      {step === "identify" ? (
        <form className={styles.form} onSubmit={sendCode} noValidate>
          <Field
            key={channel}
            label={isPhone ? "Mobile number" : "Email"}
            type={isPhone ? "tel" : "email"}
            inputMode={isPhone ? "numeric" : "email"}
            autoComplete={isPhone ? "tel-national" : "email"}
            placeholder={isPhone ? "98XXXXXXXX" : "you@example.com"}
            hint={isPhone ? "We'll text you a code. Nepali mobile numbers only." : "We'll email you a code."}
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            error={error}
            required
          />
          <Button type="submit" loading={busy} disabled={!identifier.trim()}>
            Send code
          </Button>
          <Button
            variant="quiet"
            onClick={() => {
              setChannel(isPhone ? "email" : "phone");
              setIdentifier("");
              setError("");
            }}
          >
            {isPhone ? "Use email instead" : "Use phone instead"}
          </Button>
        </form>
      ) : (
        <form className={styles.form} onSubmit={verify} noValidate>
          <Field
            label="6-digit code"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            placeholder="123456"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            error={error}
            autoFocus
            inputClassName={styles.codeInput}
          />
          <Button type="submit" loading={busy} disabled={code.length !== 6}>
            Continue
          </Button>
          <div className={styles.row}>
            <Button variant="quiet" onClick={sendCode} disabled={wait > 0 || busy}>
              {wait > 0 ? `Resend in ${wait}s` : "Send a new code"}
            </Button>
            <Button variant="quiet" onClick={() => { setStep("identify"); setError(""); }}>
              Change {isPhone ? "number" : "email"}
            </Button>
          </div>
        </form>
      )}

      <Notice>Every event is reviewed by our team before it goes live.</Notice>
      {process.env.NODE_ENV === "development" && step === "identify" && (
        <Button variant="quiet" onClick={demoSignIn} loading={busy}>
          Try the demo host (development only)
        </Button>
      )}
    </section>
  );
}
