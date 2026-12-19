"use client";

import { useEffect, useRef } from "react";

/** After this long with no activity the assistant goes back to its opening screen. */
export const IDLE_RESET_MS = 10 * 60 * 1000;

export type IdleState = {
  hasMessages: boolean;
  sending: boolean;
  waitingApproval: boolean;
  draft: string;
  listening: boolean;
  queued: number;
};

/** Never reset while something is happening or half done: a reply in flight, a card waiting, typed text, the mic open, queued messages. */
export function canIdleReset(state: IdleState): boolean {
  return (
    state.hasMessages && !state.sending && !state.waitingApproval && !state.listening && state.queued === 0 && state.draft.trim() === ""
  );
}

/** Calls `onIdle` once the screen has been quiet for `ms`. `activityKey` changes whenever anything happens, which restarts the clock. */
export function useIdleReset(activityKey: unknown, state: IdleState, onIdle: () => void, ms: number = IDLE_RESET_MS) {
  const latest = useRef({ state, onIdle });
  latest.current = { state, onIdle };
  // biome-ignore lint/correctness/useExhaustiveDependencies: the key is the restart signal
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (canIdleReset(latest.current.state)) latest.current.onIdle();
    }, ms);
    return () => window.clearTimeout(timer);
  }, [activityKey, ms]);
}
