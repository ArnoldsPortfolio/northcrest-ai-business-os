"use client";

import { Mic, MicOff } from "lucide-react";

/** Turns speech into text in the message box. Nothing is sent until you press Enter. */
export function DictateButton({ active, onToggle }: { active: boolean; onToggle: () => void }) {
  const label = active ? "Stop dictating" : "Dictate a message";
  return (
    <button
      type="button"
      aria-pressed={active}
      aria-label={label}
      title={label}
      onClick={onToggle}
      className={`grid h-11 w-11 shrink-0 place-items-center rounded-full transition-colors hover:bg-ink/10 motion-reduce:transition-none ${
        active ? "bg-ink/10 text-ink" : "text-muted"
      }`}
    >
      {active ? <MicOff size={19} aria-hidden /> : <Mic size={19} aria-hidden />}
    </button>
  );
}
