"use client";

import { Button } from "@/components/ui/button";

export function ListenGesturePrompt({ onAllow }: { onAllow: () => void }) {
  return (
    <div
      aria-live="polite"
      className="fixed bottom-24 left-1/2 z-[46] flex w-[min(100%-2rem,28rem)] -translate-x-1/2 items-center justify-between gap-3 rounded-2xl border border-line bg-paper px-4 py-3 text-sm shadow-lg"
    >
      <p>The microphone needs a tap before the Personal Assistant can listen.</p>
      <Button type="button" size="sm" onClick={onAllow}>
        Allow microphone
      </Button>
    </div>
  );
}
