"use client";

import type { OrbAgent } from "@/components/agent-orb/orb";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { SendButton } from "@/features/assistant/components/SendButton";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { useEffect, useRef } from "react";

export function AskBar({
  draft,
  sending,
  phase,
  onDraft,
  onSend,
  onListen,
}: {
  draft: string;
  sending: boolean;
  phase: ListenPhase;
  onDraft: (value: string) => void;
  onSend: () => void;
  onListen: () => void;
}) {
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    field.current?.focus();
  }, []);
  return (
    <form
      className="glass-tile sticky bottom-0 z-20 mt-3 flex items-center gap-2 rounded-full py-2 pl-5 pr-2 focus-within:ring-1 focus-within:ring-ink/25"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <label className="sr-only" htmlFor="home-ask">
        Ask your assistant
      </label>
      <input
        id="home-ask"
        ref={field}
        value={draft}
        disabled={sending}
        onChange={(event) => onDraft(event.target.value)}
        placeholder="Ask your assistant…"
        className="min-w-0 flex-1 bg-transparent py-2.5 text-base text-ink outline-none focus-visible:outline-none placeholder:text-muted"
      />
      <SendButton disabled={sending || draft.trim().length === 0} />
      <ListenButton phase={phase} onToggle={onListen} agent={"assistant" satisfies OrbAgent} appearance="mic" />
    </form>
  );
}
