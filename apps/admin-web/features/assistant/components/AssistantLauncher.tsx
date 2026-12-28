"use client";

import { MessageCircle, X } from "lucide-react";

/** The round button. The chat bubble opens just above it, and the same button closes it. */
export function AssistantLauncher({ count, open = false, onOpen }: { count: number; open?: boolean; onOpen: () => void }) {
  return (
    <button
      type="button"
      aria-label={open ? "Close Personal Assistant Agent" : "Open Personal Assistant Agent"}
      aria-expanded={open}
      aria-keyshortcuts="Control+J Meta+J"
      onClick={onOpen}
      className="fixed bottom-6 right-4 max-md:bottom-24 z-[45] grid h-14 w-14 place-items-center rounded-full border border-line bg-accent-strong text-white shadow-[0_12px_32px_-12px_rgb(0_0_0/0.6)]"
    >
      {open ? <X size={22} aria-hidden /> : <MessageCircle size={22} aria-hidden />}
      {count > 0 && !open ? (
        <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full border border-line bg-paper px-1 text-[10px] font-semibold text-ink">
          {count > 9 ? "9+" : count}
        </span>
      ) : null}
    </button>
  );
}
