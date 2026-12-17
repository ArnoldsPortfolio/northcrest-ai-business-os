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
