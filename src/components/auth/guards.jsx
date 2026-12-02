"use client";

import { Button, Card, EmptyState, Skeleton } from "@/components/ui";
import { useAuth } from "./AuthProvider";
import LoginForm from "./LoginForm";
import styles from "./guards.module.css";

function GuardLoading() {
  return (
    <div className={styles.loading} aria-busy="true">
      <Skeleton height={28} width="40%" radius={12} />
      <Skeleton height={16} width="70%" />
      <Skeleton height={16} width="55%" />
      <span className="z-sr-only" role="status">
        Checking your account
      </span>
    </div>
  );
}

/**
 * The inline sign-in prompt the guards show instead of redirecting. Props: title, reason (one sentence
 * saying why), onSuccess(user) (optional; the guard re-renders its children by itself once signed in).
 */
export function LoginPrompt({ title = "Sign in to continue", reason, onSuccess }) {
  return (
    <div className={styles.prompt}>
      <Card padding="lg" className={styles.card}>
        <h1 className={styles.title}>{title}</h1>
        {reason && <p className={styles.reason}>{reason}</p>}
        <LoginForm onSuccess={onSuccess} />
      </Card>
    </div>
  );
}

/**
 * Show children only to signed-in visitors; anyone else sees the sign-in prompt in place (no redirect,
 * so the URL and any state stay). Props: reason (why sign-in is needed), title, fallback (loading UI).
 */
export function RequireAuth({ children, reason, title, fallback }) {
  const { status } = useAuth();
  if (status === "loading") return fallback ?? <GuardLoading />;
  if (status === "anon") return <LoginPrompt reason={reason} title={title} />;
  return children;
}

/**
 * Signed in AND a member of a host (owner or staff). Props: owner (only owners), allowNoHost (let signed-in
 * users without a host through, for the onboarding screen), reason, fallback.
 */
export function RequireHost({ children, owner = false, allowNoHost = false, reason, fallback }) {
  const { status, memberships } = useAuth();
  if (status === "loading") return fallback ?? <GuardLoading />;
  if (status === "anon") return <LoginPrompt reason={reason ?? "Sign in to manage your listings."} />;
  if (allowNoHost) return children;
  if (memberships.length === 0) {
    return (
      <div className={styles.prompt}>
        <EmptyState
          title="You don't have a host account yet"
          text="Set up your host profile to list events, activities, classes, shows or a restaurant."
          action={<Button href="/host">Host your event</Button>}
        />
      </div>
    );
  }
  if (owner && !memberships.some((membership) => membership.role === "owner")) {
    return (
      <div className={styles.prompt}>
        <EmptyState title="Only the owner can do this" text="Ask the owner of your host account, or use the scanner." />
      </div>
    );
  }
  return children;
}

/** Signed in AND role "admin". Everyone else gets a plain "not for you" message (the API refuses them too). */
export function RequireAdmin({ children, fallback }) {
  const { status, isAdmin } = useAuth();
  if (status === "loading") return fallback ?? <GuardLoading />;
  if (status === "anon") return <LoginPrompt reason="Sign in with an admin account." />;
  if (!isAdmin) {
    return (
      <div className={styles.prompt}>
        <EmptyState
          title="This page is for ZOURE admins"
          text="Your account doesn't have admin access."
          action={<Button href="/">Back to home</Button>}
        />
      </div>
    );
  }
  return children;
}
