"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/components/auth/AuthProvider";
import { initialOf } from "@/lib/format";
import styles from "./Navbar.module.css";

/**
 * The account control in the navbar: "Sign in" (opens the login modal) when signed out, an avatar with a
 * menu when signed in: My tickets, Saved, Profile, Settings, Host dashboard (if the user has a host),
 * Admin (if role admin) and Sign out.
 */
export default function AccountMenu() {
  const { status, user, memberships, isAdmin, openLogin, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);
  const buttonRef = useRef(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event) {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    }
    function onKeyDown(event) {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (status === "loading") return <span className={styles.accountSlot} aria-hidden="true" />;

  if (status === "anon") {
    return (
      <button type="button" className={styles.signIn} onClick={() => openLogin()}>
        Sign in
      </button>
    );
  }

  const identity = user?.name || user?.phone || user?.email || "Your account";
  const close = () => setOpen(false);

  return (
    <div
      className={styles.account}
      ref={rootRef}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        className={styles.avatarButton}
        aria-label="Account menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span className={styles.avatar}>{initialOf(user?.name || user?.email || user?.phone)}</span>
      </button>
      {open && (
        <div id={menuId} className={styles.menu}>
          <p className={styles.identity}>{identity}</p>
          <ul className={styles.menuList}>
            <li>
              <Link href="/account/tickets" className={styles.menuItem} onClick={close}>
                My tickets
              </Link>
            </li>
            <li>
              <Link href="/account/saved" className={styles.menuItem} onClick={close}>
                Saved
              </Link>
            </li>
            <li>
              <Link href="/account/profile" className={styles.menuItem} onClick={close}>
                Profile
              </Link>
            </li>
            <li>
              <Link href="/account/settings" className={styles.menuItem} onClick={close}>
                Settings
              </Link>
            </li>
            <li>
              {memberships.length > 0 ? (
                <Link href="/host/dashboard" className={styles.menuItem} onClick={close}>
                  Host dashboard
                </Link>
              ) : (
                <Link href="/host" target="_blank" rel="noopener" className={styles.menuItem} onClick={close}>
                  Host your event
                </Link>
              )}
            </li>
            {isAdmin && (
              <li>
                <Link href="/admin" className={styles.menuItem} onClick={close}>
                  Admin
                </Link>
              </li>
            )}
            <li className={styles.divider}>
              <button
                type="button"
                className={styles.menuItem}
                onClick={() => {
                  close();
                  signOut();
                }}
              >
                Sign out
              </button>
            </li>
          </ul>
        </div>
      )}
    </div>
  );
}
