"use client";

import { Button } from "@/components/ui/button";
import type { ThreadSummary } from "@/features/assistant/types";
import { cn } from "@/lib/utils";
import { useState } from "react";
import { cleanedTitle, formatChatTime, historyTitle } from "./history";

export function ChatHistory({
  threads,
  activeId,
  busy,
  onNew,
  onOpen,
  onRename,
  onDelete,
}: {
  threads: ThreadSummary[];
  activeId: string | null;
  busy: boolean;
  onNew: () => void;
  onOpen: (id: string) => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  return (
    <aside aria-label="Chat history" className="flex min-h-0 flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-medium">Chats</h2>
        <Button type="button" size="sm" variant="outline" onClick={onNew} disabled={busy}>
          New chat
        </Button>
      </div>
      <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto lg:max-h-[560px]">
        {threads.map((thread) => (
          <li key={thread.id}>
            <HistoryRow
              thread={thread}
              active={thread.id === activeId}
              busy={busy}
              onOpen={onOpen}
              onRename={onRename}
              onDelete={onDelete}
            />
          </li>
        ))}
      </ul>
    </aside>
  );
}

function HistoryRow({
  thread,
  active,
  busy,
  onOpen,
  onRename,
  onDelete,
}: {
  thread: ThreadSummary;
  active: boolean;
  busy: boolean;
  onOpen: (id: string) => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(thread.title);
  const stamp = formatChatTime(thread.updatedAt);

  if (editing) {
    return (
      <form
        className="flex flex-col gap-2 rounded-xl border border-line p-2"
        onSubmit={(event) => {
          event.preventDefault();
          void save(thread.id, draft, onRename, () => setEditing(false));
        }}
      >
        <label className="sr-only" htmlFor={`rename-${thread.id}`}>
          Chat title
        </label>
        <input
          id={`rename-${thread.id}`}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          className="rounded-lg border border-line bg-paper px-2 py-1 text-sm text-ink"
        />
        <span className="flex gap-2">
          <Button type="submit" size="sm">
            Save
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </span>
      </form>
    );
  }

  return (
    <div className={cn("rounded-xl border border-line px-2 py-2", active ? "bg-ink text-paper" : "bg-paper text-ink")}>
      <button type="button" className="w-full text-left" onClick={() => onOpen(thread.id)}>
        <span className="block truncate text-sm font-medium">{historyTitle(thread.title)}</span>
        {stamp ? <span className="block text-[11px] opacity-80">{stamp}</span> : null}
      </button>
      <span className="mt-1 flex gap-2">
        <button
          type="button"
          className="text-[11px] underline opacity-80"
          disabled={busy}
          onClick={() => {
            setDraft(thread.title);
            setEditing(true);
          }}
        >
          Rename
        </button>
        <button type="button" className="text-[11px] underline opacity-80" disabled={busy} onClick={() => void onDelete(thread.id)}>
          Delete
        </button>
      </span>
    </div>
  );
}

async function save(id: string, draft: string, onRename: (id: string, title: string) => Promise<void>, done: () => void) {
  const title = cleanedTitle(draft);
  if (!title) return;
  await onRename(id, title);
  done();
}
