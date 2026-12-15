import { orbForAgentKey, type OrbAgent } from "@/components/agent-orb/orb";
import type { FleetUpdate } from "@/features/fleet/types";
import type { AgentMetric } from "@/features/metrics/types";
import type { RunNote } from "./types";

export type FeedItem = {
  id: string;
  at: string;
  who: string;
  action: string;
  kind: "agent" | "engineer" | "workflow";
};

export type ActiveLine = { text: string; orb: OrbAgent | null };

export function activityFeed(updates: FleetUpdate[], runs: RunNote[]): FeedItem[] {
  const fromFleet: FeedItem[] = updates.map((row) => ({
    id: row.id,
    at: row.createdAt,
    who: row.actorName,
    action: row.summary,
    kind: row.actorKind,
  }));
  const fromRuns: FeedItem[] = runs.map((row) => ({
    id: row.id,
    at: row.at,
    who: row.name,
    action: runAction(row.status),
    kind: "workflow",
  }));
  return [...fromFleet, ...fromRuns].sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 8);
}

export function activeLine(metrics: AgentMetric[], updates: FleetUpdate[]): ActiveLine {
  const running = metrics
    .filter((row) => row.status !== "idle")
    .sort((a, b) => Date.parse(b.lastActivityAt) - Date.parse(a.lastActivityAt));
  const chosen = running[0];
  if (!chosen) return { text: "Nothing is running", orb: null };
  const recent = updates.find((row) => row.actorName === chosen.displayName);
  const action = recent?.summary ?? "Working";
  return { text: `${chosen.displayName} · ${action}`, orb: orbForAgentKey(chosen.agentKey) };
}

function runAction(status: string): string {
  if (status === "running") return "Run in progress";
  if (status === "succeeded") return "Run finished";
  if (status === "failed" || status === "dead_letter") return "Run needs a look";
  return `Run ${status}`;
}
