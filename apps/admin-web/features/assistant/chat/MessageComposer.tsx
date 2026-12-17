"use client";

import type { OrbAgent } from "@/components/agent-orb/orb";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { Send, Square } from "lucide-react";
import { useEffect, useLayoutEffect, useRef } from "react";
import { fitHeight, shouldSubmit } from "./composer-keys";

/** The message box. It grows with the text, sends on Enter, keeps unsent text, and turns Send into Stop while the agent writes. */
export function MessageComposer({
  draft,
  sending,
  phase,
  onDraft,
  onSend,
  onStop,
  onListen,
  agent = "assistant",
  label = "Ask your assistant",
  placeholder = "Ask your assistant…",
  disabled = false,
  fieldId = "home-ask",
}: {
  draft: string;
  sending: boolean;
  phase: ListenPhase;
  onDraft: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  onListen: () => void;
  agent?: OrbAgent;
  label?: string;
  placeholder?: string;
  disabled?: boolean;
  fieldId?: string;
}) {
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    field.current?.focus();
  }, []);
  // biome-ignore lint/correctness/useExhaustiveDependencies: refit whenever the text changes
  useLayoutEffect(() => {
    const box = field.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${fitHeight(box.scrollHeight)}px`;
  }, [draft]);
  const canSend = !disabled && !sending && draft.trim().length > 0;
  return (
    <form
      className="glass-tile sticky bottom-0 z-20 mt-3 flex items-end gap-2 rounded-3xl py-2 pl-5 pr-2 transition-shadow duration-200 focus-within:ring-1 focus-within:ring-ink/30 motion-reduce:transition-none"
      onSubmit={(event) => {
        event.preventDefault();
        if (canSend) onSend();
      }}
    >
      <label className="sr-only" htmlFor={fieldId}>
        {label}
      </label>
      <textarea
        id={fieldId}
        ref={field}
        rows={1}
        value={draft}
        disabled={disabled}
        onChange={(event) => onDraft(event.target.value)}
        onKeyDown={(event) => {
          if (!shouldSubmit(event)) return;
          event.preventDefault();
          if (canSend) onSend();
        }}
        placeholder={placeholder}
        className="min-w-0 flex-1 resize-none bg-transparent py-2.5 text-base leading-snug text-ink outline-none placeholder:text-muted focus-visible:outline-none"
      />
      {sending ? (
        <button
          type="button"
          onClick={onStop}
          aria-label="Stop generating"
          title="Stop generating"
          className="flex h-11 shrink-0 items-center gap-2 rounded-full border border-ink/25 px-4 text-sm font-medium text-ink transition-colors hover:bg-ink/10 active:scale-95 motion-reduce:transition-none"
        >
          <Square size={14} aria-hidden fill="currentColor" />
          Stop
        </button>
      ) : (
        <button
          type="submit"
          disabled={!canSend}
          aria-label="Send"
          title="Send (Enter)"
          className="flex h-11 shrink-0 items-center gap-2 rounded-full bg-ink px-4 text-sm font-medium text-paper transition-[opacity,transform] hover:opacity-90 active:scale-95 disabled:cursor-not-allowed disabled:opacity-30 motion-reduce:transition-none"
        >
          Send
          <Send size={16} aria-hidden />
        </button>
      )}
      <ListenButton phase={phase} onToggle={onListen} agent={agent} appearance="mic" />
    </form>
  );
}
