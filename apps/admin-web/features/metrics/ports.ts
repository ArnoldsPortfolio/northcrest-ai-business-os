import type { AgentDetail, AgentMetric, Kpi, VolumePoint, VolumeRange } from "./types";

export interface MetricsPort {
  getKpis(): Promise<Kpi[]>;
  getTaskVolume(range: VolumeRange): Promise<VolumePoint[]>;
  getAgentMetrics(): Promise<AgentMetric[]>;
  getAgentDetail(agentKey: string): Promise<AgentDetail | null>;
}
