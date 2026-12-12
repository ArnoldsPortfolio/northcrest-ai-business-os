import type { FleetUpdate } from "@/features/fleet/types";
import type { FlowGraph, LivePulse } from "./types";

/**
 * Maps agent_activity rows onto nodes. A row belongs to the agent whose title matches the actor name.
 * Flows inherit the pulse of the agent that owns them. Engineer rows never pulse a node.
 */
export function pulsesFromActivity(updates: FleetUpdate[], graph: FlowGraph): LivePulse[] {
  const agentByName = new Map(graph.nodes.filter((node) => node.kind === "agent").map((node) => [node.title.toLowerCase(), node.id]));
  const byAgent = new Map<string, LivePulse>();
  for (const update of updates) {
    const agentId = agentByName.get(update.actorName.toLowerCase());
    if (update.actorKind !== "agent" || !agentId) continue;
    byAgent.set(agentId, mergePulse(byAgent.get(agentId), agentId, update));
  }
  return withOwnedFlows([...byAgent.values()], graph);
}

/** The newest row decides the status, so a later success clears an earlier error. */
function mergePulse(current: LivePulse | undefined, nodeId: string, update: FleetUpdate): LivePulse {
  if (!current) return { nodeId, status: update.status, lastActivityAt: update.createdAt, count: 1 };
  const newer = Date.parse(update.createdAt) > Date.parse(current.lastActivityAt);
  if (!newer) return { ...current, count: current.count + 1 };
  return { nodeId, status: update.status, lastActivityAt: update.createdAt, count: current.count + 1 };
}

function withOwnedFlows(agentPulses: LivePulse[], graph: FlowGraph): LivePulse[] {
  const result = [...agentPulses];
  for (const pulse of agentPulses) {
    const owned = graph.nodes.filter((node) => node.ownerAgentId === pulse.nodeId);
    for (const flow of owned) result.push({ ...pulse, nodeId: flow.id });
  }
  return result;
}

/** Counts and recent runs for one node, from the rows of the agent that runs it. */
export function activityForNode(nodeId: string, updates: FleetUpdate[], graph: FlowGraph) {
  const node = graph.nodes.find((candidate) => candidate.id === nodeId);
  const agentId = node?.kind === "agent" ? node.id : node?.ownerAgentId;
  const agent = graph.nodes.find((candidate) => candidate.id === agentId);
  const rows = agent
    ? updates
        .filter((update) => update.actorKind === "agent" && update.actorName.toLowerCase() === agent.title.toLowerCase())
        .sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
    : [];
  return {
    recentRuns: rows.slice(0, 8).map((row) => ({ id: row.id, summary: row.summary, status: row.status, at: row.createdAt })),
    errorCount: rows.filter((row) => row.status === "error").length,
    attentionCount: rows.filter((row) => row.status === "attention").length,
  };
}
