"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth/AuthProvider";
import { Skeleton } from "./ui";

/** Same shape the organizer screens always used, now backed by the site-wide sign-in. */
export const useHostAuth = () => {
  const { status, user, memberships, signOut, refreshUser } = useAuth();
  return {
    status,
    user: user && { ...user, organizer_id: memberships[0]?.host_id ?? null },
    signOut,
    refreshUser,
  };
};

export function HostAuthProvider({ children }) {
  return children;
}

/**
 * Wrap a screen that needs an organizer. Sends visitors to sign in or onboarding as needed.
 * Pass `allowNoOrganizer` for the onboarding screen itself.
 */
export function RequireHost({ children, allowNoOrganizer = false }) {
  const { status, user } = useHostAuth();
  const router = useRouter();
  const target = status === "anon" ? "/host" : status === "ready" && !allowNoOrganizer && !user?.organizer_id ? "/host/onboarding" : null;

  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  if (status !== "ready" || target) return <Skeleton lines={4} label="Loading your account" />;
  return children;
}
