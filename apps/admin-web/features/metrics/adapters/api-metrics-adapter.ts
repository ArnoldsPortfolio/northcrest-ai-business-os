import { mapActivity, mapMetric } from "@/features/shared/dashboard-mappers";
import type { DashboardDto, DashboardSource } from "@/features/shared/dashboard-source";
import type { MetricsPort } from "../ports";
import type { AgentDetail, AgentMetric, Kpi, VolumePoint, VolumeRange } from "../types";
import { bucketActivity } from "../volume";

/**
 * Reads only GET /v1/dashboard. That payload has totals and the latest 80 activity rows but no history,
 * so sparklines stay empty and the volume chart is bucketed from those rows. A later read model can fill both.
 */
export class ApiMetricsAdapter implements MetricsPort {
  constructor(
    private readonly source: DashboardSource,
    private readonly now: () => number = Date.now,
  ) {}

  async getKpis(): Promise<Kpi[]> {
    const data = await this.source.load();
    return kpisFromDashboard(data);
  }

  async getTaskVolume(range: VolumeRange): Promise<VolumePoint[]> {
    const data = await this.source.load();
    return bucketActivity(data.activity.map(mapActivity), range, this.now());
  }

  async getAgentMetrics(): Promise<AgentMetric[]> {
    const data = await this.source.load();
    return data.metrics.map(mapMetric);
  }

  async getAgentDetail(agentKey: string): Promise<AgentDetail | null> {
    const data = await this.source.load();
    const row = data.metrics.find((metric) => metric.agent_key === agentKey);
    if (!row) return null;
    const metric = mapMetric(row);
    const recentRuns = data.activity
      .filter((activity) => activity.actor_name === metric.displayName)
      .slice(0, 8)
      .map((activity) => ({
        id: activity.id,
        summary: activity.summary,
        status: mapActivity(activity).status,
        at: activity.created_at,
      }));
    return { metric, recentRuns, trend: [] };
  }
}

export function kpisFromDashboard(data: DashboardDto): Kpi[] {
  const metrics = data.metrics.map(mapMetric);
  const tasks = metrics.reduce((sum, metric) => sum + metric.tasksRun, 0);
  const weighted = metrics.reduce((sum, metric) => sum + metric.successRate * metric.tasksRun, 0);
  const success = tasks === 0 ? 0 : weighted / tasks;
  const latency = metrics.length === 0 ? 0 : metrics.reduce((sum, metric) => sum + metric.latencyMs, 0) / metrics.length;
  const base = { deltaPct: null, series: [] as number[] };
  return [
    { id: "tasks", label: "Tasks run", value: tasks, format: "count", ...base },
    { id: "success", label: "Success rate", value: Math.round(success * 10) / 10, format: "percent", ...base },
    { id: "latency", label: "Avg latency", value: Math.round(latency), format: "ms", lowerIsBetter: true, ...base },
    { id: "leads", label: "Open leads", value: data.counts.leads, format: "count", ...base },
    { id: "quotes", label: "Quotes waiting", value: data.counts.quotes_waiting, format: "count", ...base },
    { id: "escalations", label: "Escalations", value: data.counts.open_escalations, format: "count", lowerIsBetter: true, ...base },
  ];
}
