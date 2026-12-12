"use client";

import { useEffect, useMemo, useState } from "react";
import type { FlowGraphPort } from "./ports";
import { PulseStore } from "./pulse-store";

export const POLL_MS = 5000;

/** Polls getLivePulses on an interval and feeds the store. Returns the store and whether the last poll failed. */
export function useLivePulses(port: FlowGraphPort, intervalMs: number = POLL_MS) {
  const store = useMemo(() => new PulseStore(), []);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const pulses = await port.getLivePulses();
        if (!alive) return;
        store.update(pulses);
        setPaused(false);
      } catch {
        if (alive) setPaused(true);
      }
    };
    poll();
    const pollTimer = setInterval(poll, intervalMs);
    const fadeTimer = setInterval(() => store.refresh(), 1000);
    return () => {
      alive = false;
      clearInterval(pollTimer);
      clearInterval(fadeTimer);
    };
  }, [port, store, intervalMs]);

  return { store, paused };
}
