"use client";

import { AudioLines, X } from "lucide-react";

/** Starts a voice conversation with the assistant. While one is running it ends it. */
export function VoiceConversationButton({ active, onToggle }: { active: boolean; onToggle: () => void }) {
  const label = active ? "End voice conversation" : "Start voice conversation";
  return (
    <button
      type="button"
      aria-pressed={active}
      aria-label={label}
      aria-keyshortcuts="Alt+L"
      title={`${label} (Alt+L)`}
      onClick={onToggle}
      className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-accent-strong text-white transition-transform hover:opacity-90 active:scale-95 motion-reduce:transition-none"
    >
      {active ? <X size={18} aria-hidden /> : <AudioLines size={20} aria-hidden />}
    </button>
  );
}
