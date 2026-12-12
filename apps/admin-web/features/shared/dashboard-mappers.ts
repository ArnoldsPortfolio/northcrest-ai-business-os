import type { FleetUpdate } from "@/features/fleet/types";
import type { AgentMetric, AgentStatus } from "@/features/metrics/types";
import { toActivityStatus } from "./activity";
import type { ActivityDto, MetricDto } from "./dashboard-source";
import { toSector } from "./sectors";

export function toAgentStatus(raw: string): AgentStatus {
  const value = raw.toLowerCase();
  if (value === "healthy" || value === "attention" || value === "idle" || value === "error") return value;
  return "attention";
}

export function mapMetric(row: MetricDto): AgentMetric {
  return {
    agentKey: row.agent_key,
    displayName: row.display_name,
    sector: toSector(row.sector),
    status: toAgentStatus(row.status),
    tasksRun: Number(row.tasks_run),
    successRate: Number(row.success_rate),
    errorRate: Number(row.error_rate),
    latencyMs: Number(row.latency_ms),
    costUsd: Number(row.cost_amount),
    tokens: Number(row.tokens),
    handoffs: Number(row.handoffs),
    escalations: Number(row.escalations),
    lastActivityAt: row.last_activity,
  };
}

export function mapActivity(row: ActivityDto): FleetUpdate {
  return {
    id: row.id,
    sector: toSector(row.sector),
    actorKind: row.actor_kind === "engineer" ? "engineer" : "agent",
    actorName: row.actor_name,
    summary: row.summary,
    status: toActivityStatus(row.status),
    createdAt: row.created_at,
  };
}
