import { mockSessionState } from "@/features/session/adapters/mock-session-adapter";
import { SeededRandom, hashString } from "@/features/shared/prng";
import type { Sector } from "@/features/shared/sectors";
import type { MetricsPort } from "../ports";
import type { AgentDetail, AgentMetric, AgentStatus, Kpi, RunRecord, VolumePoint, VolumeRange } from "../types";
import { bucketCount } from "../volume";

type AgentSeed = [key: string, name: string, sector: Sector, status: AgentStatus, tasks: number, success: number, latency: number];

const FLEET: AgentSeed[] = [
  ["intake", "Intake", "Marketing", "healthy", 1280, 96, 420],
  ["qualification", "Qualification", "Sales", "healthy", 960, 94, 180],
  ["quoting", "Quoting", "Sales", "attention", 410, 88, 510],
  ["scheduling", "Scheduling", "Operations", "healthy", 740, 97, 260],
  ["escalation", "Escalation", "Operations", "attention", 110, 100, 90],
  ["payments", "Payments", "Finance", "error", 330, 91, 390],
  ["manager_summary", "Manager summary", "Finance", "idle", 70, 100, 800],
  ["follow_up", "Follow-up", "Customer Service", "healthy", 2100, 99, 140],
  ["reviews", "Reviews", "Customer Service", "healthy", 190, 100, 200],
  ["voice", "Voice receptionist", "Customer Service", "healthy", 540, 93, 700],
];

const RUN_SUMMARIES = [
  "Stored a new lead and queued the first reply",
  "Scored a lead at tier B",
  "Held a slot for a customer",
  "Deferred an SMS that landed inside quiet hours",
  "Sent a quote link on the preferred channel",
  "Retried a payment link after a timeout",
  "Opened a callback task with an SLA clock",
  "Wrote the nightly ten-line digest",
];

const RANGE_BASE: Record<VolumeRange, number> = { "24h": 46, "7d": 640, "30d": 610 };

export class MockMetricsAdapter implements MetricsPort {
  constructor(private readonly now: () => number = Date.now) {}

  private random(salt: string): SeededRandom {
    return new SeededRandom(hashString(`${mockSessionState.activeTenantId}:${salt}`));
  }

  private scale(): number {
    return mockSessionState.activeTenantId === "tenant-ridgeline" ? 0.62 : 1;
  }

  async getAgentMetrics(): Promise<AgentMetric[]> {
    const factor = this.scale();
    return FLEET.map(([key, name, sector, status, tasks, success, latency], index) => ({
      agentKey: key,
      displayName: name,
      sector,
      status,
      tasksRun: Math.round(tasks * factor),
      successRate: success,
      errorRate: Math.round((100 - success) * 10) / 10,
      latencyMs: latency,
      costUsd: Math.round(tasks * factor * 0.0042 * 100) / 100,
      tokens: Math.round(tasks * factor * 410),
      handoffs: Math.round(tasks * factor * 0.12),
      escalations: status === "attention" ? 6 + index : index % 3,
      lastActivityAt: new Date(this.now() - (index + 1) * 3 * 60_000).toISOString(),
    }));
  }

  async getKpis(): Promise<Kpi[]> {
    const metrics = await this.getAgentMetrics();
    const tasks = metrics.reduce((sum, metric) => sum + metric.tasksRun, 0);
    const series = (salt: string, base: number, spread: number) => this.series(salt, base, spread);
    return [
      { id: "tasks", label: "Tasks run", value: tasks, format: "count", deltaPct: 8.4, series: series("tasks", 180, 60) },
      { id: "success", label: "Success rate", value: 95.6, format: "percent", deltaPct: 1.2, series: series("success", 95, 3) },
      {
        id: "latency",
        label: "Avg latency",
        value: 369,
        format: "ms",
        deltaPct: -4.1,
        lowerIsBetter: true,
        series: series("latency", 370, 60),
      },
      {
        id: "leads",
        label: "Open leads",
        value: Math.round(42 * this.scale()),
        format: "count",
        deltaPct: 12.5,
        series: series("leads", 40, 12),
      },
      {
        id: "quotes",
        label: "Quotes waiting",
        value: Math.round(9 * this.scale()),
        format: "count",
        deltaPct: -9.0,
        series: series("quotes", 9, 4),
      },
      {
        id: "escalations",
        label: "Escalations",
        value: 3,
        format: "count",
        deltaPct: 50,
        lowerIsBetter: true,
        series: series("esc", 3, 2),
      },
    ];
  }

  async getTaskVolume(range: VolumeRange): Promise<VolumePoint[]> {
    const random = this.random(`volume:${range}`);
    const count = bucketCount(range);
    const base = RANGE_BASE[range] * this.scale();
    return Array.from({ length: count }, (_, index) => {
      const wave = 0.65 + 0.35 * Math.sin((index / count) * Math.PI * 2 + 1);
      const completed = Math.round(base * wave * random.between(0.8, 1.15));
      return { label: this.label(range, index, count), completed, failed: Math.round(completed * random.between(0.01, 0.06)) };
    });
  }

  async getAgentDetail(agentKey: string): Promise<AgentDetail | null> {
    const metric = (await this.getAgentMetrics()).find((row) => row.agentKey === agentKey);
    if (!metric) return null;
    const random = this.random(`detail:${agentKey}`);
    const recentRuns: RunRecord[] = Array.from({ length: 6 }, (_, index) => ({
      id: `${agentKey}-${index}`,
      summary: RUN_SUMMARIES[random.int(0, RUN_SUMMARIES.length - 1)],
      status: index === 1 && metric.status !== "healthy" ? "attention" : "ok",
      at: new Date(this.now() - (index + 1) * 11 * 60_000).toISOString(),
    }));
    return { metric, recentRuns, trend: this.series(`trend:${agentKey}`, 60, 25) };
  }

  private series(salt: string, base: number, spread: number): number[] {
    const random = this.random(`series:${salt}`);
    return Array.from(
      { length: 24 },
      (_, index) => Math.round((base + Math.sin(index / 3) * spread * 0.5 + random.between(-spread, spread) * 0.5) * 10) / 10,
    );
  }

  private label(range: VolumeRange, index: number, count: number): string {
    const back = count - 1 - index;
    const at = new Date(this.now() - back * (range === "24h" ? 3_600_000 : 86_400_000));
    if (range === "24h") return `${String(at.getUTCHours()).padStart(2, "0")}:00`;
    return `${at.getUTCMonth() + 1}/${at.getUTCDate()}`;
  }
}
