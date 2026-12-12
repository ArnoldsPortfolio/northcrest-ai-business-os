import type { AgentMetric, AgentStatus, Kpi, VolumePoint } from "./types";

export type Tone = "good" | "warn" | "bad" | "neutral" | "info";

export type KpiView = { id: string; label: string; display: string; deltaLabel: string | null; tone: Tone; hasSeries: boolean };

export function formatKpiValue(kpi: Pick<Kpi, "value" | "format">): string {
  if (kpi.format === "percent") return `${kpi.value.toFixed(1)}%`;
  if (kpi.format === "ms") return `${Math.round(kpi.value)} ms`;
  return Math.round(kpi.value).toLocaleString("en-US");
}

function deltaTone(kpi: Kpi): Tone {
  if (kpi.deltaPct === null || kpi.deltaPct === 0) return "neutral";
  const improving = kpi.lowerIsBetter ? kpi.deltaPct < 0 : kpi.deltaPct > 0;
  return improving ? "good" : "bad";
}

export function toKpiView(kpi: Kpi): KpiView {
  const delta = kpi.deltaPct;
  const arrow = delta !== null && delta > 0 ? "+" : "";
  return {
    id: kpi.id,
    label: kpi.label,
    display: formatKpiValue(kpi),
    deltaLabel: delta === null ? null : `${arrow}${delta.toFixed(1)}%`,
    tone: deltaTone(kpi),
    hasSeries: kpi.series.length > 1,
  };
}

export type AgentSortKey = "displayName" | "sector" | "status" | "tasksRun" | "successRate" | "latencyMs" | "costUsd" | "lastActivityAt";
export type SortDirection = "asc" | "desc";

const STATUS_RANK: Record<AgentStatus, number> = { error: 0, attention: 1, idle: 2, healthy: 3 };

function compareBy(key: AgentSortKey, a: AgentMetric, b: AgentMetric): number {
  if (key === "status") return STATUS_RANK[a.status] - STATUS_RANK[b.status];
  if (key === "lastActivityAt") return Date.parse(a.lastActivityAt) - Date.parse(b.lastActivityAt);
  const left = a[key];
  const right = b[key];
  if (typeof left === "number" && typeof right === "number") return left - right;
  return String(left).localeCompare(String(right));
}

export function sortAgents(rows: AgentMetric[], key: AgentSortKey, direction: SortDirection): AgentMetric[] {
  const sign = direction === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => sign * compareBy(key, a, b) || a.displayName.localeCompare(b.displayName));
}

export function nextSort(
  current: { key: AgentSortKey; direction: SortDirection },
  key: AgentSortKey,
): { key: AgentSortKey; direction: SortDirection } {
  if (current.key !== key) return { key, direction: "asc" };
  return { key, direction: current.direction === "asc" ? "desc" : "asc" };
}

export function statusTone(status: AgentStatus): Tone {
  if (status === "healthy") return "good";
  if (status === "attention") return "warn";
  if (status === "error") return "bad";
  return "neutral";
}

export function volumeTotals(points: VolumePoint[]): { completed: number; failed: number; failureRate: number } {
  const completed = points.reduce((sum, point) => sum + point.completed, 0);
  const failed = points.reduce((sum, point) => sum + point.failed, 0);
  const total = completed + failed;
  return { completed, failed, failureRate: total === 0 ? 0 : Math.round((failed / total) * 1000) / 10 };
}
