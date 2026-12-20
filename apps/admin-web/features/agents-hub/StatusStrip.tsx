"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import type { OrbAgent } from "@/components/agent-orb/orb";
import { LIVE_AGENTS } from "./agents";

export function StatusStrip({ text, active }: { text: string; active: OrbAgent | null }) {
  return (
    <div className="glass-tile flex items-center gap-3 rounded-full px-3 py-2" aria-live="polite">
      <div className="flex shrink-0 items-center gap-1.5" aria-hidden>
        {LIVE_AGENTS.map((agent) => (
          <AgentOrb
            key={agent.key}
            agent={agent.orb ?? "assistant"}
            state={agent.orb === active ? "speaking" : "idle"}
            size={24}
            decorative
          />
        ))}
      </div>
      <p className="min-w-0 truncate text-sm text-ink">{text}</p>
    </div>
  );
}
