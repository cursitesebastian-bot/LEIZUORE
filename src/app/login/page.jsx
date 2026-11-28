import { Suspense } from "react";
import { Card, Skeleton } from "@/components/ui";
import LoginPage from "@/components/auth/LoginPage";
import styles from "@/components/auth/guards.module.css";

export const metadata = {
  title: "Sign in",
  robots: { index: false },
};

function LoginFallback() {
  return (
    <div className={styles.prompt}>
      <Card padding="lg" className={styles.card} aria-busy="true">
        <h1 className={styles.title}>Sign in to ZOURE</h1>
        <Skeleton height={48} radius={14} />
        <Skeleton height={44} radius={999} />
      </Card>
    </div>
  );
}

// LoginPage reads ?next= with useSearchParams, which needs a Suspense boundary under Cache Components.
export default function Page() {
  return (
    <Suspense fallback={<LoginFallback />}>
      <LoginPage />
    </Suspense>
  );
}
