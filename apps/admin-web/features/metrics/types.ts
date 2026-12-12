import type { ActivityStatus } from "@/features/shared/activity";
import type { Sector } from "@/features/shared/sectors";

export type AgentStatus = "healthy" | "attention" | "idle" | "error";

export type AgentMetric = {
  agentKey: string;
  displayName: string;
  sector: Sector;
  status: AgentStatus;
  tasksRun: number;
  successRate: number;
  errorRate: number;
  latencyMs: number;
  costUsd: number;
  tokens: number;
  handoffs: number;
  escalations: number;
  lastActivityAt: string;
};

export type KpiFormat = "count" | "percent" | "ms";

export type Kpi = {
  id: string;
  label: string;
  value: number;
  format: KpiFormat;
  /** Percent change against the previous period. Null when there is no baseline. */
  deltaPct: number | null;
  /** Higher is better unless this is true (latency, escalations). */
  lowerIsBetter?: boolean;
  /** Empty when the source keeps no history. The card then hides the sparkline. */
  series: number[];
};

export type VolumeRange = "24h" | "7d" | "30d";
export type VolumePoint = { label: string; completed: number; failed: number };

export type RunRecord = { id: string; summary: string; status: ActivityStatus; at: string };
export type AgentDetail = { metric: AgentMetric; recentRuns: RunRecord[]; trend: number[] };
