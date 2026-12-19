"use client";

import { MessageCircle } from "lucide-react";

export function AssistantLauncher({ count, onOpen }: { count: number; onOpen: () => void }) {
  return (
    <button
      type="button"
      aria-label="Open Personal Assistant Agent"
      aria-keyshortcuts="Control+J Meta+J"
      onClick={onOpen}
      className="fixed bottom-6 right-4 max-md:bottom-24 z-[45] grid h-14 w-14 place-items-center rounded-full border border-line bg-accent text-white shadow-[0_12px_32px_-12px_rgb(0_0_0/0.6)]"
    >
      <MessageCircle size={22} aria-hidden />
      {count > 0 ? (
        <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full border border-line bg-paper px-1 text-[10px] font-semibold text-ink">
          {count > 9 ? "9+" : count}
        </span>
      ) : null}
    </button>
  );
}
