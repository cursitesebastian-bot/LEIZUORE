"use client";
import { useCallback, useEffect, useState } from "react";

/**
 * Runs an async loader and exposes { data, error, loading, reload }.
 * Pass a stable `load` (wrap in useCallback) – it re-runs when `load` changes.
 */
export function useAsync(load) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    load()
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((error) => !cancelled && setState((s) => ({ data: s.data, error, loading: false })));
    return () => {
      cancelled = true;
    };
  }, [load, tick]);

  const reload = useCallback(() => {
    setState((s) => ({ ...s, error: null, loading: true }));
    setTick((t) => t + 1);
  }, []);

  return { ...state, reload };
}
