"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import type { OrbAgent } from "@/components/agent-orb/orb";
import { Button } from "@/components/ui/button";
import { Mic, MicOff } from "lucide-react";
import type { ListenPhase } from "../listen/opening";

export function ListenButton({
  phase,
  onToggle,
  agent,
}: {
  phase: ListenPhase;
  onToggle: () => void;
  agent?: OrbAgent;
}) {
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
      <ListenMark listening={listening} agent={agent} />
      {listening ? "Listening" : "Listen"}
    </Button>
  );
}

function ListenMark({ listening, agent }: { listening: boolean; agent?: OrbAgent }) {
  if (listening && agent) return <AgentOrb agent={agent} state="listening" size={24} decorative />;
  if (listening) return <MicOff className="h-4 w-4" aria-hidden />;
  return <Mic className="h-4 w-4" aria-hidden />;
}
