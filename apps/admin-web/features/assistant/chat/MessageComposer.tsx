"use client";

import type { OrbAgent } from "@/components/agent-orb/orb";
import { DictateButton } from "@/features/assistant/components/DictateButton";
import { MicStrip } from "@/features/assistant/components/MicStrip";
import { VoiceConversationButton } from "@/features/assistant/components/VoiceConversationButton";
import type { ListenPhase } from "@/features/assistant/listen/opening";
import { ArrowUp, FileText, Film, Image as ImageIcon, Plus, Square, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef } from "react";
import { ACCEPT, type PendingFile, sizeLabel } from "./attachments";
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
  onDictate,
  mode = "call",
  focusNonce = 0,
  files = [],
  onAddFiles,
  onRemoveFile,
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
  /** When given, a mic button dictates into the box and the round button starts a voice conversation. */
  onDictate?: () => void;
  mode?: "off" | "dictate" | "call";
  /** Bumped when the owner taps Other, so the box takes focus for a custom reply. */
  focusNonce?: number;
  /** Files picked with the + button. They wait here until the message is sent. */
  files?: PendingFile[];
  onAddFiles?: (picked: File[]) => void;
  onRemoveFile?: (key: string) => void;
}) {
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    field.current?.focus();
  }, []);
  useEffect(() => {
    if (focusNonce > 0) field.current?.focus();
  }, [focusNonce]);
  // biome-ignore lint/correctness/useExhaustiveDependencies: refit whenever the text changes
  useLayoutEffect(() => {
    const box = field.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${fitHeight(box.scrollHeight)}px`;
  }, [draft]);
  const picker = useRef<HTMLInputElement>(null);
  const readyFiles = files.filter((item) => item.status === "ready").length;
  const uploading = files.some((item) => item.status === "uploading");
  const canSend = !disabled && !uploading && (draft.trim().length > 0 || readyFiles > 0);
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
        <MicStrip
          readBars={readBars}
          reducedMotion={reducedMotion}
          status={callStatus}
          mode={mode}
          onEnd={mode === "dictate" && onDictate ? onDictate : onListen}
          voiceNote={voiceNote}
        />
      ) : null}
      {files.length > 0 ? (
        <ul aria-label="Attached files" className="mb-2 flex flex-wrap gap-2">
          {files.map((item) => (
            <FileChip key={item.key} item={item} onRemove={() => onRemoveFile?.(item.key)} />
          ))}
        </ul>
      ) : null}
      <form
        className="glass-tile flex bottom-0 z-20 mt-3 flex items-end gap-2 rounded-3xl py-2 pl-5 pr-2 transition-shadow duration-200 focus-within:ring-1 focus-within:ring-ink/30 motion-reduce:transition-none"
        onSubmit={(event) => {
          event.preventDefault();
          if (canSend) onSend();
        }}
      >
        {onAddFiles ? (
          <>
            <input
              ref={picker}
              type="file"
              multiple
              accept={ACCEPT}
              tabIndex={-1}
              aria-hidden
              className="sr-only"
              data-attach-input
              onChange={(event) => {
                const picked = Array.from(event.target.files ?? []);
                event.target.value = "";
                if (picked.length > 0) onAddFiles(picked);
              }}
            />
            <button
              type="button"
              aria-label="Add photos, videos or documents"
              title="Add photos, videos or documents"
              disabled={disabled}
              onClick={() => picker.current?.click()}
              className="grid h-11 w-11 shrink-0 place-items-center rounded-full border border-ink/25 text-ink transition-colors hover:bg-ink/10 active:scale-95 disabled:opacity-50 motion-reduce:transition-none"
            >
              <Plus size={18} aria-hidden />
            </button>
          </>
        ) : null}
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
          placeholder={files.length > 0 ? "Add a note…" : placeholder}
          className="min-w-0 flex-1 resize-none bg-transparent py-2.5 text-base leading-snug text-ink outline-none placeholder:text-muted focus-visible:outline-none"
        />
        {onDictate ? <DictateButton active={phase === "listening" && mode === "dictate"} onToggle={onDictate} /> : null}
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
        {readyFiles > 0 && !sending ? (
          <button
            type="submit"
            aria-label="Send"
            title="Send"
            disabled={!canSend}
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-accent-strong text-white disabled:opacity-50"
          >
            <ArrowUp size={18} aria-hidden />
          </button>
        ) : null}
        <VoiceConversationButton active={phase === "listening" && mode === "call"} onToggle={onListen} />
      </form>
    </div>
  );
}

function FileChip({ item, onRemove }: { item: PendingFile; onRemove: () => void }) {
  const Icon = item.kind === "image" ? ImageIcon : item.kind === "video" ? Film : FileText;
  const failed = item.status === "failed";
  return (
    <li
      className={`chat-enter flex min-h-10 max-w-full items-center gap-2 rounded-2xl border px-3 py-1 text-sm ${failed ? "border-red-400/60" : "border-ink/20"} glass-card`}
    >
      <Icon size={16} aria-hidden className="shrink-0 text-muted" />
      <span className="min-w-0">
        <span className="block max-w-[14rem] truncate text-ink">{item.name}</span>
        <output className="block text-xs text-muted">
          {item.status === "uploading" ? "Adding…" : failed ? (item.error ?? "Could not add") : sizeLabel(item.size)}
        </output>
      </span>
      <button
        type="button"
        aria-label={`Remove ${item.name}`}
        onClick={onRemove}
        className="grid h-8 w-8 shrink-0 place-items-center rounded-full hover:bg-ink/10"
      >
        <X size={14} aria-hidden />
      </button>
    </li>
  );
}
