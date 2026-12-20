"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { HUB_AGENTS } from "./agents";
import { chatHref } from "./chips";

export function AgentsHub() {
  const router = useRouter();

  function open(key: string) {
    router.push(chatHref(key));
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <header className="text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-ink">
          Your <span className="font-serif italic">agents</span>
        </h1>
        <p className="mt-1 text-sm text-muted">Tap an orb to open its chat.</p>
      </header>
      <div className="grid grid-cols-3 gap-3">
        {HUB_AGENTS.map((agent) => {
          if (agent.placeholder || !agent.orb) {
            return (
              <div key={agent.key} className="glass-tile flex flex-col items-center gap-3 rounded-3xl px-2 py-4 opacity-60">
                <span aria-hidden className="h-24 w-24 rounded-full border border-dashed border-ink/30" />
                <span className="text-center text-sm font-medium text-ink">{agent.title}</span>
                <span className="text-xs text-muted">Coming soon</span>
              </div>
            );
          }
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
      <Link href="/approvals" className="glass-tile rounded-2xl px-4 py-3 text-center text-sm font-medium text-ink">
        Agent approvals
      </Link>
    </div>
  );
}
