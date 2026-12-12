import { describe, expect, it } from "vitest";
import type { AgentMetric, Kpi } from "../types";
import { formatKpiValue, nextSort, sortAgents, toKpiView, volumeTotals } from "../view-models";

const agent = (over: Partial<AgentMetric>): AgentMetric => ({
  agentKey: "a",
  displayName: "Alpha",
  sector: "Sales",
  status: "healthy",
  tasksRun: 10,
  successRate: 90,
  errorRate: 10,
  latencyMs: 100,
  costUsd: 1,
  tokens: 1,
  handoffs: 0,
  escalations: 0,
  lastActivityAt: "2026-01-01T00:00:00Z",
  ...over,
});

describe("kpi view", () => {
  it("formats by kind", () => {
    expect(formatKpiValue({ value: 95.64, format: "percent" })).toBe("95.6%");
    expect(formatKpiValue({ value: 369.4, format: "ms" })).toBe("369 ms");
    expect(formatKpiValue({ value: 5120, format: "count" })).toBe("5,120");
  });

  it("treats a falling latency as good and rising escalations as bad", () => {
    const latency: Kpi = { id: "l", label: "L", value: 1, format: "ms", deltaPct: -4, lowerIsBetter: true, series: [1, 2] };
    const esc: Kpi = { id: "e", label: "E", value: 1, format: "count", deltaPct: 50, lowerIsBetter: true, series: [] };
    expect(toKpiView(latency).tone).toBe("good");
    expect(toKpiView(esc).tone).toBe("bad");
    expect(toKpiView(esc).hasSeries).toBe(false);
  });

  it("shows no delta when there is no baseline", () => {
    const kpi: Kpi = { id: "x", label: "X", value: 3, format: "count", deltaPct: null, series: [] };
    expect(toKpiView(kpi).deltaLabel).toBeNull();
    expect(toKpiView(kpi).tone).toBe("neutral");
  });
});

describe("agent sorting", () => {
  const rows = [
    agent({ agentKey: "b", displayName: "Beta", tasksRun: 5, status: "error" }),
    agent({ agentKey: "a", displayName: "Alpha", tasksRun: 50, status: "healthy" }),
    agent({ agentKey: "c", displayName: "Cleo", tasksRun: 20, status: "attention" }),
  ];

  it("sorts numbers both ways without mutating the input", () => {
    expect(sortAgents(rows, "tasksRun", "desc").map((row) => row.agentKey)).toEqual(["a", "c", "b"]);
    expect(sortAgents(rows, "tasksRun", "asc").map((row) => row.agentKey)).toEqual(["b", "c", "a"]);
    expect(rows[0].agentKey).toBe("b");
  });

  it("ranks problem statuses first when ascending", () => {
    expect(sortAgents(rows, "status", "asc").map((row) => row.status)).toEqual(["error", "attention", "healthy"]);
  });

  it("toggles direction on the same column and resets on a new one", () => {
    expect(nextSort({ key: "tasksRun", direction: "asc" }, "tasksRun")).toEqual({ key: "tasksRun", direction: "desc" });
    expect(nextSort({ key: "tasksRun", direction: "desc" }, "latencyMs")).toEqual({ key: "latencyMs", direction: "asc" });
  });
});

describe("volume totals", () => {
  it("sums and computes the failure rate", () => {
    const totals = volumeTotals([
      { label: "a", completed: 90, failed: 5 },
      { label: "b", completed: 5, failed: 0 },
    ]);
    expect(totals).toEqual({ completed: 95, failed: 5, failureRate: 5 });
    expect(volumeTotals([]).failureRate).toBe(0);
  });
});
