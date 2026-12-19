"use client";

import type { OrbAgent } from "@/components/agent-orb/orb";
import { ListenButton } from "@/features/assistant/components/ListenButton";
import { MicStrip } from "@/features/assistant/components/MicStrip";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { Send, Square, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef } from "react";
import { fitHeight, shouldSubmit } from "./composer-keys";
import type { QueuedMessage } from "./message-queue";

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
  queue = [],
  queuePaused = false,
  onUnqueue,
  onResume,
  readBars,
  reducedMotion = false,
  callStatus = "listening",
  voiceNote,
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
  queue?: QueuedMessage[];
  queuePaused?: boolean;
  onUnqueue?: (id: string) => void;
  onResume?: () => void;
  readBars?: () => number[];
  reducedMotion?: boolean;
  callStatus?: "listening" | "thinking" | "speaking";
  voiceNote?: string;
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
  const canSend = !disabled && draft.trim().length > 0;
  return (
    <div className="sticky bottom-0 z-20 mt-3">
      {queue.length > 0 ? (
        <ul aria-label="Queued messages" className="mb-2 space-y-1.5">
          {queue.map((item) => (
            <li
              key={item.id}
              className="chat-enter flex items-center gap-2 rounded-2xl border border-ink/15 glass-card px-3 py-1.5 text-sm text-muted"
            >
              <span className="shrink-0 text-xs uppercase tracking-wide">Queued</span>
              <span className="min-w-0 flex-1 truncate text-ink">{item.text}</span>
              <button
                type="button"
                aria-label="Remove queued message"
                onClick={() => onUnqueue?.(item.id)}
                className="grid h-6 w-6 place-items-center rounded-full hover:bg-ink/10"
              >
                <X size={13} aria-hidden />
              </button>
            </li>
          ))}
          {queuePaused && !sending ? (
            <li>
              <button
                type="button"
                onClick={onResume}
                className="rounded-full border border-ink/20 px-3 py-1 text-xs text-ink hover:bg-ink/10"
              >
                Send queued messages
              </button>
            </li>
          ) : null}
        </ul>
      ) : null}
      {phase === "listening" && readBars ? (
        <MicStrip readBars={readBars} reducedMotion={reducedMotion} status={callStatus} onEnd={onListen} voiceNote={voiceNote} />
      ) : null}
      <form
        className="glass-tile flex bottom-0 z-20 mt-3 flex items-end gap-2 rounded-3xl py-2 pl-5 pr-2 transition-shadow duration-200 focus-within:ring-1 focus-within:ring-ink/30 motion-reduce:transition-none"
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
        <ListenButton phase={phase} onToggle={onListen} agent={agent} appearance="mic" />
        {sending ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop generating"
            title="Stop generating"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full border border-ink/25 text-ink transition-colors hover:bg-ink/10 active:scale-95 motion-reduce:transition-none"
          >
            <Square size={14} aria-hidden fill="currentColor" />
          </button>
        ) : null}
        <button
          type="submit"
          disabled={!canSend}
          aria-label={sending ? "Add to queue" : "Send"}
          title={sending ? "Add to queue (Enter)" : "Send (Enter)"}
          className="flex h-11 shrink-0 items-center gap-2 rounded-full bg-accent px-4 text-sm font-medium text-white transition-[opacity,transform] hover:opacity-90 active:scale-95 disabled:cursor-not-allowed disabled:opacity-100 motion-reduce:transition-none"
        >
          {sending ? "Queue" : "Send"}
          <Send size={16} aria-hidden />
        </button>
      </form>
    </div>
  );
}
