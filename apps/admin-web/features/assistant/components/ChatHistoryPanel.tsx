"use client";

import { ChatHistory } from "@/features/agents-desk/ChatHistory";
import type { ThreadSummary } from "@/features/assistant/types";
import { History } from "lucide-react";

export function HistoryButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      aria-label="Chat history"
      aria-expanded={open}
      title="Chat history"
      onClick={onToggle}
      className="flex h-11 shrink-0 items-center gap-2 rounded-full border border-ink/15 px-4 text-sm text-ink"
    >
      <History size={18} aria-hidden />
      <span className="max-sm:sr-only">History</span>
    </button>
  );
}

/** Past chats for this agent. Opening one closes the panel and shows that chat. */
export function HistoryPanel({
  threads,
  activeId,
  busy,
  onNew,
  onOpen,
  onRename,
  onDelete,
  onClose,
}: {
  threads: ThreadSummary[];
  activeId: string | null;
  busy: boolean;
  onNew: () => Promise<void>;
  onOpen: (id: string) => Promise<void>;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onClose: () => void;
}) {
  return (
    <div className="glass-tile mt-3 rounded-3xl p-4">
      <ChatHistory
        threads={threads}
        activeId={activeId}
        busy={busy}
        onNew={() => {
          void onNew().then(onClose);
        }}
        onOpen={(id) => {
          void onOpen(id).then(onClose);
        }}
        onRename={onRename}
        onDelete={onDelete}
      />
    </div>
  );
}

/** Past chats always on screen, inside the chat. The History button still opens rename and delete. */
export function RecentChats({
  threads,
  activeId,
  busy,
  onNew,
  onOpen,
}: {
  threads: ThreadSummary[];
  activeId: string | null;
  busy: boolean;
  onNew: () => Promise<void>;
  onOpen: (id: string) => Promise<void>;
}) {
  if (threads.length === 0) return null;
  const chip = "shrink-0 rounded-full border px-3 py-1.5 text-sm transition-colors disabled:opacity-50";
  return (
    <nav aria-label="Recent chats" className="-mx-1 mt-3 flex gap-2 overflow-x-auto px-1 pb-1">
      <button type="button" disabled={busy} onClick={() => void onNew()} className={`${chip} border-ink/15 text-ink`}>
        + New chat
      </button>
      {threads.slice(0, 8).map((item) => (
        <button
          key={item.id}
          type="button"
          disabled={busy}
          aria-current={item.id === activeId ? "true" : undefined}
          onClick={() => void onOpen(item.id)}
          className={`${chip} max-w-48 truncate ${item.id === activeId ? "border-ink/40 bg-ink/10 text-ink" : "border-ink/10 text-muted hover:text-ink"}`}
        >
          {item.title.trim() || "New chat"}
        </button>
      ))}
    </nav>
  );
}
