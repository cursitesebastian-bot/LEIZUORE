"use client";

import { createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore } from "react";
import LoginModal from "./LoginModal";
import { getAuthState, getServerAuthState, refreshUser, signOut, startAuth, subscribeAuth } from "./authStore";

const AuthContext = createContext(null);
const NO_MEMBERSHIPS = Object.freeze([]);

/**
 * Wraps the app (see src/app/layout.jsx). Loads the saved session, keeps the user fresh, and owns the
 * login modal so any component can ask for it with `useAuth().openLogin(...)`.
 */
export function AuthProvider({ children }) {
  const auth = useSyncExternalStore(subscribeAuth, getAuthState, getServerAuthState);
  const [request, setRequest] = useState(null);

  useEffect(() => {
    startAuth();
  }, []);

  const openLogin = useCallback((options = {}) => {
    const current = getAuthState();
    if (current.status === "ready") {
      options.onSuccess?.(current.user);
      return;
    }
    setRequest({ reason: options.reason ?? null, onSuccess: options.onSuccess ?? null });
  }, []);

  const closeLogin = useCallback(() => setRequest(null), []);

  function handleSuccess(user) {
    const onSuccess = request?.onSuccess;
    setRequest(null);
    onSuccess?.(user);
  }

  const value = {
    status: auth.status,
    user: auth.user,
    memberships: auth.user?.memberships ?? NO_MEMBERSHIPS,
    isAdmin: auth.user?.role === "admin",
    openLogin,
    signOut,
    refreshUser,
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
      <LoginModal open={Boolean(request)} reason={request?.reason} onClose={closeLogin} onSuccess={handleSuccess} />
    </AuthContext.Provider>
  );
}

/**
 * @returns {{
 *   status: "loading"|"anon"|"ready",        // loading until the saved session has been checked
 *   user: import("@/lib/api/types").Me|null,
 *   memberships: import("@/lib/api/types").Membership[],   // hosts the user belongs to
 *   isAdmin: boolean,
 *   openLogin: (options?: {reason?: string, onSuccess?: (user) => void}) => void,  // calls onSuccess at once if already signed in
 *   signOut: () => Promise<void>,
 *   refreshUser: () => Promise<import("@/lib/api/types").Me>
 * }}
 */
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within an AuthProvider.");
  return context;
}
