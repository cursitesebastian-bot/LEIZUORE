"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { saved as savedApi } from "@/lib/api";
import styles from "./SavedProvider.module.css";

const SavedContext = createContext(null);
const NONE = new Set();

/**
 * Knows which listings the signed-in user has saved (GET /me/saved/ids) and saves / unsaves them
 * optimistically (PUT / DELETE /me/saved/{id}); a failed call puts the heart back and says so.
 * Signed-out visitors can tap a heart too: it opens the login modal and saves after sign-in.
 * Mounted once in the root layout, inside AuthProvider.
 */
export function SavedProvider({ children }) {
  const { status, user, openLogin } = useAuth();
  const userId = status === "ready" ? (user?.id ?? null) : null;
  const [loaded, setLoaded] = useState({ userId: null, ids: NONE });
  const [message, setMessage] = useState({ text: "", failed: false });
  const writes = useRef(new Map()); // listingId -> { wanted, done, uid }: our latest change and when it finished (null = in flight)
  const clock = useRef(0); // orders fetch starts against write completions
  const queues = useRef(new Map()); // listingId -> promise of the last request (requests run in order)
  const applyRef = useRef(null); // lets a failed request call `apply` again after a re-login

  useEffect(() => {
    if (!userId) return undefined;
    const controller = new AbortController();
    const startedAt = ++clock.current;
    savedApi.ids({ signal: controller.signal }).then(
      ({ ids }) => {
        // The list may have been read before one of our own saves reached the server: our changes that were
        // still in flight, or finished after this request started, win over what the server sent.
        const merged = new Set(ids ?? []);
        writes.current.forEach(({ wanted, done, uid }, id) => {
          if (uid === userId && (done === null || done > startedAt)) {
            if (wanted) merged.add(id);
            else merged.delete(id);
          }
        });
        setLoaded({ userId, ids: merged });
      },
      () => {}, // hearts stay empty; saving still works
    );
    return () => controller.abort();
  }, [userId]);

  useEffect(() => {
    if (!message.text) return undefined;
    const timer = setTimeout(() => setMessage({ text: "", failed: false }), 4000);
    return () => clearTimeout(timer);
  }, [message]);

  const ids = loaded.userId === userId && userId ? loaded.ids : NONE;

  const apply = useCallback((uid, listingId, wanted) => {
    writes.current.set(listingId, { wanted, done: null, uid });
    setLoaded((previous) => {
      const next = new Set(previous.userId === uid ? previous.ids : []);
      if (wanted) next.add(listingId);
      else next.delete(listingId);
      return { userId: uid, ids: next };
    });
    const tail = (queues.current.get(listingId) ?? Promise.resolve())
      .then(() => (wanted ? savedApi.save(listingId) : savedApi.unsave(listingId)))
      .then(
        () => {
          if (queues.current.get(listingId) === tail) writes.current.set(listingId, { wanted, done: ++clock.current, uid });
          setMessage({ text: wanted ? "Saved." : "Removed from saved.", failed: false });
        },
        (error) => {
          if (queues.current.get(listingId) === tail) writes.current.delete(listingId);
          setLoaded((previous) => {
            // Put the heart back, unless the user already changed their mind again.
            if (previous.userId !== uid || previous.ids.has(listingId) !== wanted) return previous;
            const next = new Set(previous.ids);
            if (wanted) next.delete(listingId);
            else next.add(listingId);
            return { userId: uid, ids: next };
          });
          if (error?.status === 401) {
            // The session ended behind our back: ask for a sign-in and redo the change afterwards.
            openLogin({
              reason: "Your session ended. Sign in again and we'll finish saving this.",
              onSuccess: (signedIn) => applyRef.current(signedIn.id, listingId, wanted),
            });
            return;
          }
          setMessage({
            text: error?.status === 0 ? "Couldn't reach ZOURE. Your change wasn't saved." : "Couldn't update your saved list. Try again.",
            failed: true,
          });
        },
      )
      .finally(() => {
        if (queues.current.get(listingId) === tail) queues.current.delete(listingId);
      });
    queues.current.set(listingId, tail);
  }, [openLogin]);

  useEffect(() => {
    applyRef.current = apply;
  });

  const isSaved = useCallback((listingId) => ids.has(listingId), [ids]);

  const setSaved = useCallback(
    (listingId, wanted) => {
      if (!userId) {
        openLogin({
          reason: "Sign in to save this. It will be waiting on your saved list.",
          onSuccess: (signedIn) => apply(signedIn.id, listingId, wanted),
        });
        return;
      }
      apply(userId, listingId, wanted);
    },
    [userId, apply, openLogin],
  );

  const toggle = useCallback((listingId) => setSaved(listingId, !ids.has(listingId)), [setSaved, ids]);

  const value = { isSaved, toggle, setSaved, count: ids.size, loading: status === "loading" };

  return (
    <SavedContext.Provider value={value}>
      {children}
      <div className="z-sr-only" role="status" aria-live="polite">
        {message.text}
      </div>
      {message.failed && (
        <p className={styles.toast} role="alert">
          {message.text}
        </p>
      )}
    </SavedContext.Provider>
  );
}

/**
 * @returns {{
 *   isSaved: (listingId: string) => boolean,
 *   toggle: (listingId: string) => void,
 *   setSaved: (listingId: string, wanted: boolean) => void,   // explicit save / unsave (e.g. "Undo")
 *   count: number, loading: boolean
 * }}
 * Signed out, toggle/setSaved open the login modal and save after sign-in.
 */
export function useSaved() {
  const context = useContext(SavedContext);
  if (!context) throw new Error("useSaved must be used within a SavedProvider.");
  return context;
}
