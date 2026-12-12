"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type Resource<T> =
  | { status: "loading"; data: null; error: null; reload: () => void }
  | { status: "ready"; data: T; error: null; reload: () => void }
  | { status: "error"; data: null; error: string; reload: () => void };

/**
 * Loads once per `key` and again on reload. With intervalMs it keeps polling and keeps the last good data
 * if a poll fails, so a blip never blanks a screen.
 */
export function useResource<T>(load: () => Promise<T>, key: string, intervalMs = 0): Resource<T> & { stale: boolean } {
  const [state, setState] = useState<{ status: "loading" | "ready" | "error"; data: T | null; error: string | null }>({
    status: "loading",
    data: null,
    error: null,
  });
  const [stale, setStale] = useState(false);
  const [nonce, setNonce] = useState(0);
  const loader = useRef(load);
  const lastKey = useRef(key);
  loader.current = load;

  // biome-ignore lint/correctness/useExhaustiveDependencies: key and nonce are the intended triggers
  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const data = await loader.current();
        if (!alive) return;
        setState({ status: "ready", data, error: null });
        setStale(false);
      } catch {
        if (!alive) return;
        setStale(true);
        setState((prev) => (prev.data ? prev : { status: "error", data: null, error: "This could not load." }));
      }
    };
    const switched = lastKey.current !== key;
    lastKey.current = key;
    setState((prev) => (switched || prev.status === "error" ? { status: "loading", data: null, error: null } : prev));
    run();
    if (intervalMs <= 0)
      return () => {
        alive = false;
      };
    const timer = setInterval(run, intervalMs);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [key, nonce, intervalMs]);

  const reload = useCallback(() => setNonce((value) => value + 1), []);
  return { ...(state as Resource<T>), reload, stale };
}
