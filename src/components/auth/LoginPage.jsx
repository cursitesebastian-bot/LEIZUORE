"use client";

import { useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button, Card } from "@/components/ui";
import { useAuth } from "./AuthProvider";
import LoginForm from "./LoginForm";
import styles from "./guards.module.css";

/** Only same-site paths: "/account/tickets" yes, "https://evil.example" or "//evil.example" no. */
export function safeNext(value) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  return value;
}

/** The /login page body. Reads `?next=` (where to go after signing in) so it needs a <Suspense> around it. */
export default function LoginPage() {
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const { status } = useAuth();

  useEffect(() => {
    if (status === "ready") router.replace(next);
  }, [status, next, router]);

  return (
    <div className={styles.prompt}>
      <Card padding="lg" className={styles.card}>
        <h1 className={styles.title}>Sign in to ZOURE</h1>
        {status === "ready" ? (
          <>
            <p className={styles.reason}>You&apos;re signed in.</p>
            <Button href={next}>Continue</Button>
          </>
        ) : (
          <>
            {next !== "/" && <p className={styles.reason}>Sign in to continue where you left off.</p>}
            <LoginForm onSuccess={() => router.replace(next)} />
          </>
        )}
      </Card>
    </div>
  );
}
