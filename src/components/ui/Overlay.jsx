"use client";

import { useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";
import { useHydrated } from "@/lib/useHydrated";
import { cx } from "./cx";
import { CloseIcon } from "./icons";
import styles from "./Overlay.module.css";

// Shared engine behind Dialog, Sheet and Drawer: portal, focus trap, Escape, scroll lock, focus restore.

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const openOverlays = []; // top of the stack is the only one that reacts to Escape and Tab
let scrollLocks = 0;
let savedOverflow = "";
let savedPaddingRight = "";

function lockScroll() {
  if (scrollLocks++ > 0) return;
  const { body, documentElement } = document;
  const scrollbar = window.innerWidth - documentElement.clientWidth;
  savedOverflow = body.style.overflow;
  savedPaddingRight = body.style.paddingRight;
  body.style.overflow = "hidden";
  if (scrollbar > 0) body.style.paddingRight = `${scrollbar}px`;
}

function unlockScroll() {
  if (--scrollLocks > 0) return;
  document.body.style.overflow = savedOverflow;
  document.body.style.paddingRight = savedPaddingRight;
}

function focusableIn(panel) {
  return Array.from(panel.querySelectorAll(FOCUSABLE)).filter(
    (element) => element.getClientRects().length > 0 && getComputedStyle(element).visibility !== "hidden",
  );
}

/**
 * Props (Dialog, Sheet and Drawer all take these):
 *  - open, onClose: controlled. Escape, the close button and a click on the backdrop call onClose.
 *  - title (required, names the dialog), description (optional, read after the title), hideTitle (visually hidden title)
 *  - footer: buttons row pinned under the scrolling body
 *  - size: "sm" (420px) | "md" (520px, default) | "lg" (760px)
 *  - dismissible: false disables Escape/backdrop close (use for a step that must finish)
 *  - initial focus goes to the first element with data-autofocus, otherwise to the panel itself.
 */
export default function Overlay({
  open,
  onClose,
  title,
  description,
  hideTitle = false,
  placement = "center",
  size = "md",
  dismissible = true,
  closeLabel = "Close",
  footer,
  className,
  children,
}) {
  const mounted = useHydrated();
  const panelRef = useRef(null);
  const pressedBackdrop = useRef(false);
  const onCloseRef = useRef(onClose);
  const dismissibleRef = useRef(dismissible);
  const titleId = useId();
  const descriptionId = useId();
  const visible = open && mounted;

  useEffect(() => {
    onCloseRef.current = onClose;
    dismissibleRef.current = dismissible;
  });

  useEffect(() => {
    if (!visible) return undefined;
    const panel = panelRef.current;
    const token = Symbol("overlay");
    const previouslyFocused = document.activeElement;
    openOverlays.push(token);
    lockScroll();
    (panel.querySelector("[data-autofocus]") ?? panel).focus({ preventScroll: true });

    function onKeyDown(event) {
      if (openOverlays[openOverlays.length - 1] !== token) return;
      if (event.key === "Escape") {
        if (dismissibleRef.current) {
          event.preventDefault();
          onCloseRef.current?.();
        }
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusableIn(panel);
      if (items.length === 0) {
        event.preventDefault();
        panel.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (!panel.contains(active) || active === panel) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      } else if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      openOverlays.splice(openOverlays.indexOf(token), 1);
      unlockScroll();
      if (previouslyFocused instanceof HTMLElement && previouslyFocused.isConnected) {
        previouslyFocused.focus({ preventScroll: true });
      }
    };
  }, [visible]);

  if (!visible) return null;

  return createPortal(
    <div
      className={cx(styles.backdrop, styles[placement])}
      onPointerDown={(event) => {
        pressedBackdrop.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        if (pressedBackdrop.current && event.target === event.currentTarget && dismissible) onClose?.();
        pressedBackdrop.current = false;
      }}
    >
      <div
        ref={panelRef}
        className={cx(styles.panel, styles[size], className)}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
      >
        <header className={styles.header}>
          <h2 id={titleId} className={cx(styles.title, hideTitle && "z-sr-only")}>
            {title}
          </h2>
          {dismissible && (
            <button type="button" className={styles.close} aria-label={closeLabel} onClick={onClose}>
              <CloseIcon size={20} />
            </button>
          )}
        </header>
        {description && (
          <p id={descriptionId} className={styles.description}>
            {description}
          </p>
        )}
        <div className={styles.body}>{children}</div>
        {footer && <footer className={styles.footer}>{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}
