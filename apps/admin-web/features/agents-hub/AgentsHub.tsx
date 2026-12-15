"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ActivityFeed } from "./ActivityFeed";
import { StatusStrip } from "./StatusStrip";
import { TonePanel } from "./TonePanel";
import { activeLine, activityFeed } from "./activity";
import { HOME_HREF } from "@/features/shell/nav";
import { HUB_AGENTS, hubAgent } from "./agents";
import type { Personality, TonePreset } from "./types";

export function AgentsHub() {
  const { session } = useSession();
  const { hub, fleet, metrics } = usePorts();
  const params = useSearchParams();
  const router = useRouter();
  const selected = hubAgent(params.get("agent") ?? "");
  const updates = useResource(() => fleet.getUpdates(), "hub-updates", 15_000);
  const rows = useResource(() => metrics.getAgentMetrics(), "hub-metrics", 15_000);
  const runs = useResource(() => hub.recentRuns(), "hub-runs", 15_000);
  const [profile, setProfile] = useState<Personality | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const canEdit = session.role === "owner";

  useEffect(() => {
    if (!selected) {
      setProfile(null);
      return;
    }
    let cancelled = false;
    setError("");
    hub
      .personality(selected.key)
      .then((next) => {
        if (!cancelled) setProfile(next);
      })
      .catch(() => {
        if (!cancelled) setError("This personality could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [hub, selected]);

  function tune(key: string) {
    router.replace(selected?.key === key ? "/agents" : `/agents?agent=${key}`);
  }

  function open(key: string) {
    if (key === "personal-assistant") {
      router.push(HOME_HREF);
      return;
    }
    tune(key);
  }

  async function save(choice: { preset: TonePreset } | { roleSummary: string }) {
    if (!selected) return;
    setPending(true);
    setError("");
    try {
      setProfile(await hub.savePersonality(selected.key, choice));
    } catch {
      setError("That tone was not saved.");
    } finally {
      setPending(false);
    }
  }

  const line = activeLine(rows.status === "ready" ? rows.data : [], updates.status === "ready" ? updates.data : []);
  const feed = activityFeed(updates.status === "ready" ? updates.data : [], runs.status === "ready" ? runs.data : []);

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <header className="text-center">
        <h1 className="text-3xl font-semibold tracking-tight text-ink">
          Your <span className="font-serif italic">agents</span>
        </h1>
        <p className="mt-1 text-sm text-muted">Tap the assistant to chat. Tap the others to set their tone.</p>
      </header>
      <div className="grid grid-cols-3 gap-3">
        {HUB_AGENTS.map((agent) => {
          const pressed = selected?.key === agent.key;
          const chat = agent.key === "personal-assistant";
          return (
            <div key={agent.key} className="glass-tile flex flex-col items-center rounded-3xl px-2 py-4">
              <button
                type="button"
                aria-pressed={pressed}
                aria-label={chat ? "Open the Personal Assistant chat" : agent.title}
                onClick={() => open(agent.key)}
                className="flex w-full flex-col items-center gap-3 transition-transform duration-200 hover:-translate-y-0.5"
              >
                <AgentOrb agent={agent.orb} state={pressed ? "speaking" : "idle"} size={96} decorative />
                <span className="text-center text-sm font-medium text-ink">{agent.title}</span>
              </button>
              {chat ? (
                <button type="button" className="mt-2 text-xs text-muted" onClick={() => tune(agent.key)}>
                  Tone
                </button>
              ) : null}
            </div>
          );
        })}
      </div>
      {selected && profile ? (
        <TonePanel
          key={`${selected.key}-${profile.roleSummary}-${profile.energy}-${profile.formality}`}
          agent={selected}
          profile={profile}
          canEdit={canEdit}
          pending={pending}
          error={error}
          onPreset={(preset) => void save({ preset })}
          onDescribe={(roleSummary) => void save({ roleSummary })}
          onClose={() => router.replace("/agents")}
        />
      ) : null}
      {selected && !profile ? <p className="text-sm text-muted">{error || "One moment."}</p> : null}
      <StatusStrip text={line.text} active={line.orb} />
      <ActivityFeed items={feed} />
    </div>
  );
}
