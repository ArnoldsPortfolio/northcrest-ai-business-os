"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useRouter } from "next/navigation";
import { ActivityFeed } from "./ActivityFeed";
import { StatusStrip } from "./StatusStrip";
import { activeLine, activityFeed } from "./activity";
import { chatHref } from "./chips";
import { HUB_AGENTS } from "./agents";

export function AgentsHub() {
  const { hub, fleet, metrics } = usePorts();
  const router = useRouter();
  const updates = useResource(() => fleet.getUpdates(), "hub-updates", 15_000);
  const rows = useResource(() => metrics.getAgentMetrics(), "hub-metrics", 15_000);
  const runs = useResource(() => hub.recentRuns(), "hub-runs", 15_000);

  function open(key: string) {
    router.push(chatHref(key));
  }

  const line = activeLine(rows.status === "ready" ? rows.data : [], updates.status === "ready" ? updates.data : []);
  const feed = activityFeed(updates.status === "ready" ? updates.data : [], runs.status === "ready" ? runs.data : []);

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <header className="text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-ink">
          Your <span className="font-serif italic">agents</span>
        </h1>
        <p className="mt-1 text-sm text-muted">Tap an orb to open its chat. Tone sits in that chat.</p>
      </header>
      <div className="grid grid-cols-3 gap-3">
        {HUB_AGENTS.map((agent) => {
          return (
            <button
              key={agent.key}
              type="button"
              aria-label={`Open ${agent.title} chat`}
              onClick={() => open(agent.key)}
              className="glass-tile flex flex-col items-center gap-3 rounded-3xl px-2 py-4 transition-transform duration-200 hover:-translate-y-0.5"
            >
              <AgentOrb agent={agent.orb} state="idle" size={96} decorative />
              <span className="text-center text-sm font-medium text-ink">{agent.title}</span>
            </button>
          );
        })}
      </div>
      <StatusStrip text={line.text} active={line.orb} />
      <ActivityFeed items={feed} />
    </div>
  );
}
