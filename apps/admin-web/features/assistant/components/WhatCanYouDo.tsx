"use client";

import { CircleHelp } from "lucide-react";

export const WHAT_CAN_YOU_DO = "What can you do?";

/** The first thing in every new chat. One tap asks the agent to list what it can help with. */
export function WhatCanYouDo({ disabled, onAsk }: { disabled: boolean; onAsk: (text: string) => void }) {
  return (
    <section aria-label="Start here">
      <button
        type="button"
        disabled={disabled}
        onClick={() => onAsk(WHAT_CAN_YOU_DO)}
        className="glass-tile flex w-full items-center gap-4 rounded-3xl p-4 text-left transition-transform duration-200 hover:-translate-y-0.5 disabled:opacity-50 motion-reduce:transition-none sm:p-5"
      >
        <CircleHelp size={28} aria-hidden className="shrink-0 text-ink" />
        <span className="min-w-0">
          <span className="block text-base font-medium leading-snug text-ink">{WHAT_CAN_YOU_DO}</span>
          <span className="block text-xs text-muted sm:text-sm">See what this agent can help with.</span>
        </span>
      </button>
    </section>
  );
}
