"use client";

import { Button } from "@/components/ui/button";
import { Mic, MicOff } from "lucide-react";
import type { ListenPhase } from "../listen/opening";

export function ListenButton({ phase, onToggle }: { phase: ListenPhase; onToggle: () => void }) {
  const listening = phase === "listening";
  const label = listening ? "Stop listening" : "Start listening";
  return (
    <Button
      type="button"
      variant={listening ? "default" : "outline"}
      size="sm"
      aria-pressed={listening}
      aria-label={label}
      aria-keyshortcuts="Alt+L"
      title={`${label} (Alt+L)`}
      data-listen-phase={phase}
      className="h-11 px-4 xl:h-8"
      onClick={onToggle}
    >
      {listening ? <MicOff className="h-4 w-4" aria-hidden /> : <Mic className="h-4 w-4" aria-hidden />}
      {listening ? "Listening" : "Listen"}
    </Button>
  );
}
