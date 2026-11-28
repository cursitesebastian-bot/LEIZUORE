"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const EMPTY = { key: null, requestId: null, data: null, error: null };

/**
 * Load data from the API in a client component.
 *
 *   const { data, error, loading, reload } = useApi(
 *     (signal) => listings.list({ category, ...locationParams(location) }, { signal }),
 *     [category, location?.lat, location?.lng],
 *   );
 *
 * - `fetcher(signal)` runs in an effect, so never during render or prerender. The request is aborted when
 *   the component unmounts or `deps` change. Put every value the fetcher uses in `deps` (primitives are best).
 * - `loading` is true until the current deps have a result. `data` is the last result for the same deps
 *   (kept while `reload()` runs); with other deps it is null unless `keepPreviousData` is set.
 * - `error` is an ApiError from the current deps' request, or null.
 * - Options: `enabled` (false waits, e.g. until a location or id exists), `pollMs` (refetch quietly every
 *   n ms, `loading` stays false), `keepPreviousData` (show the previous deps' data while loading, good for filters).
 * - `setData(next | updater)` patches the cache locally (optimistic updates).
 */
export function useApi(fetcher, deps = [], { enabled = true, pollMs = 0, keepPreviousData = false } = {}) {
  const [state, setState] = useState(EMPTY);
  const [reloads, setReloads] = useState(0);
  const [polls, setPolls] = useState(0);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const key = JSON.stringify(deps);
  const requestId = `${key}#${reloads}`;

  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    fetcherRef.current(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setState({ key, requestId, data, error: null });
      },
      (error) => {
        if (controller.signal.aborted || error?.name === "AbortError") return;
        setState((previous) => ({ key, requestId, data: previous.key === key ? previous.data : null, error }));
      },
    );
    return () => controller.abort();
  }, [key, requestId, polls, enabled]);

  useEffect(() => {
    if (!enabled || !pollMs) return undefined;
    const timer = setInterval(() => setPolls((count) => count + 1), pollMs);
    return () => clearInterval(timer);
  }, [enabled, pollMs]);

  const reload = useCallback(() => setReloads((count) => count + 1), []);
  const setData = useCallback(
    (next) =>
      setState((previous) => ({
        ...previous,
        data: typeof next === "function" ? next(previous.data) : next,
      })),
    [],
  );

  const settled = state.requestId === requestId;
  const sameKey = state.key === key;
  return {
    data: sameKey || keepPreviousData ? state.data : null,
    error: settled ? state.error : null,
    loading: enabled && !settled,
    reload,
    setData,
  };
}

/** Same hook, for async work that is not an API call (reading a file, geolocation...). */
export const useAsync = useApi;
