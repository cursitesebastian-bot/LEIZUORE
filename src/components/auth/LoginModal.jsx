"use client";

import { Sheet } from "@/components/ui";
import LoginForm from "./LoginForm";

/**
 * Sign-in as a bottom sheet (phones) / dialog. It sits above the page, so whatever the visitor was doing
 * (a booking selection, a half-filled form) is still there when it closes. Open it with
 * `useAuth().openLogin({ reason, onSuccess })` rather than rendering it yourself.
 */
export default function LoginModal({ open, reason, onClose, onSuccess }) {
  return (
    <Sheet open={open} onClose={onClose} title="Sign in to ZOURE" description={reason || undefined} size="sm">
      <LoginForm onSuccess={onSuccess} />
    </Sheet>
  );
}
