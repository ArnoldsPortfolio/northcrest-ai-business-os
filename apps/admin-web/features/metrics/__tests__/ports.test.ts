import type { DashboardDto, DashboardSource } from "@/features/shared/dashboard-source";
import { describe, expect, it, vi } from "vitest";
import { ApiMetricsAdapter } from "../adapters/api-metrics-adapter";
import { MockMetricsAdapter } from "../adapters/mock-metrics-adapter";
import type { MetricsPort } from "../ports";
import { bucketActivity } from "../volume";

const NOW = Date.parse("2026-06-10T12:30:00Z");

const dashboard: DashboardDto = {
  counts: { leads: 4, open_jobs: 2, quotes_waiting: 1, open_escalations: 3 },
  metrics: [
    {
      agent_key: "intake",
      display_name: "Intake",
      sector: "Marketing",
      status: "healthy",
      tasks_run: 100,
      success_rate: "96",
      error_rate: "4",
      latency_ms: 400,
      cost_amount: "0",
      tokens: 10,
      handoffs: 3,
      escalations: 1,
      last_activity: "2026-06-10T12:00:00Z",
    },
    {
      agent_key: "quoting",
      display_name: "Quoting",
      sector: "Sales",
      status: "attention",
      tasks_run: 100,
      success_rate: "88",
      error_rate: "12",
      latency_ms: 600,
      cost_amount: "0",
      tokens: 10,
      handoffs: 3,
      escalations: 6,
      last_activity: "2026-06-10T12:10:00Z",
    },
  ],
  activity: [
    {
      id: "1",
      sector: "Marketing",
      actor_kind: "agent",
      actor_name: "Intake",
      summary: "Stored a lead",
      status: "ok",
      created_at: "2026-06-10T12:10:00Z",
    },
    {
      id: "2",
      sector: "Marketing",
      actor_kind: "agent",
      actor_name: "Intake",
      summary: "Failed",
      status: "error",
      created_at: "2026-06-10T12:20:00Z",
    },
    {
      id: "3",
      sector: "Sales",
      actor_kind: "agent",
      actor_name: "Quoting",
      summary: "Held",
      status: "attention",
      created_at: "2026-06-01T12:20:00Z",
    },
  ],
};

function apiAdapter(): MetricsPort {
  const source = { load: vi.fn().mockResolvedValue(dashboard) } as unknown as DashboardSource;
  return new ApiMetricsAdapter(source, () => NOW);
}

describe("ApiMetricsAdapter", () => {
  it("maps agent rows and coerces numeric strings", async () => {
    const [intake] = await apiAdapter().getAgentMetrics();
    expect(intake).toMatchObject({ agentKey: "intake", successRate: 96, sector: "Marketing", status: "healthy" });
  });

  it("builds KPIs from totals with a task-weighted success rate and no fake history", async () => {
    const kpis = await apiAdapter().getKpis();
    const byId = Object.fromEntries(kpis.map((kpi) => [kpi.id, kpi]));
    expect(byId.tasks.value).toBe(200);
    expect(byId.success.value).toBe(92);
    expect(byId.escalations.value).toBe(3);
    expect(kpis.every((kpi) => kpi.series.length === 0 && kpi.deltaPct === null)).toBe(true);
  });

  it("returns an agent's own recent runs, or null for an unknown key", async () => {
    const adapter = apiAdapter();
    const detail = await adapter.getAgentDetail("intake");
    expect(detail?.recentRuns.map((run) => run.id)).toEqual(["1", "2"]);
    expect(detail?.recentRuns[1].status).toBe("error");
    expect(await adapter.getAgentDetail("nobody")).toBeNull();
  });

  it("buckets activity into the requested range", async () => {
    const day = await apiAdapter().getTaskVolume("24h");
    expect(day).toHaveLength(24);
    expect(day.reduce((sum, point) => sum + point.completed, 0)).toBe(1);
    expect(day.reduce((sum, point) => sum + point.failed, 0)).toBe(1);
    const month = await apiAdapter().getTaskVolume("30d");
    expect(month).toHaveLength(30);
    expect(month.reduce((sum, point) => sum + point.completed, 0)).toBe(2);
  });

  it("propagates a failed load so the UI can show its error state", async () => {
    const source = { load: vi.fn().mockRejectedValue(new Error("down")) } as unknown as DashboardSource;
    await expect(new ApiMetricsAdapter(source).getKpis()).rejects.toThrow("down");
  });
});

describe("bucketActivity", () => {
  it("ignores rows outside the window", () => {
    const points = bucketActivity(
      [{ id: "x", sector: "Sales", actorKind: "agent", actorName: "Q", summary: "s", status: "ok", createdAt: "2020-01-01T00:00:00Z" }],
      "7d",
      NOW,
    );
    expect(points).toHaveLength(7);
    expect(points.every((point) => point.completed === 0)).toBe(true);
  });
});

describe("MockMetricsAdapter", () => {
  const adapter = new MockMetricsAdapter(() => NOW);

  it("is deterministic and sized per range", async () => {
    expect(await adapter.getTaskVolume("7d")).toEqual(await adapter.getTaskVolume("7d"));
    expect(await adapter.getTaskVolume("24h")).toHaveLength(24);
    expect(await adapter.getTaskVolume("30d")).toHaveLength(30);
  });

  it("uses fictional agent names only and gives every KPI a sparkline", async () => {
    const kpis = await adapter.getKpis();
    expect(kpis.length).toBeGreaterThanOrEqual(6);
    expect(kpis.every((kpi) => kpi.series.length > 1)).toBe(true);
    expect((await adapter.getAgentMetrics()).map((row) => row.displayName)).toContain("Voice receptionist");
  });
});
