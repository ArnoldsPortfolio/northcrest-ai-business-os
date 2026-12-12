import type { DashboardDto, DashboardSource } from "@/features/shared/dashboard-source";
import { describe, expect, it, vi } from "vitest";
import { ApiFlowAdapter, overlayStudio } from "../adapters/api-flow-adapter";
import { MockFlowAdapter } from "../adapters/mock-flow-adapter";
import { buildCatalogGraph } from "../catalog";
import { glowIntensity } from "../glow";
import type { FlowGraphPort } from "../ports";

vi.mock("@/lib/api", () => ({ api: vi.fn() }));
import { api } from "@/lib/api";

const NOW = Date.parse("2026-06-10T12:00:00Z");

const dashboard: DashboardDto = {
  counts: { leads: 0, open_jobs: 0, quotes_waiting: 0, open_escalations: 0 },
  metrics: [],
  activity: [
    {
      id: "1",
      sector: "Sales",
      actor_kind: "agent",
      actor_name: "Quoting",
      summary: "Held a quote",
      status: "attention",
      created_at: new Date(NOW - 5000).toISOString(),
    },
    {
      id: "2",
      sector: "Sales",
      actor_kind: "engineer",
      actor_name: "Jordan Hale",
      summary: "Edited settings",
      status: "ok",
      created_at: new Date(NOW - 1000).toISOString(),
    },
  ],
};

function apiAdapter(): FlowGraphPort {
  vi.mocked(api).mockResolvedValue({
    nodes: [{ id: "f7", detail: "API says: margin floor." }],
    edges: [
      { source: "f1", target: "f2", label: "text lead" },
      { source: "zzz", target: "f2", label: "bad" },
    ],
  });
  const source = { load: vi.fn().mockResolvedValue(dashboard) } as unknown as DashboardSource;
  return new ApiFlowAdapter(source);
}

describe("ApiFlowAdapter", () => {
  it("keeps the frozen catalog and overlays API descriptions", async () => {
    const graph = await apiAdapter().getGraph();
    expect(graph.nodes.filter((node) => node.kind === "flow")).toHaveLength(23);
    expect(graph.nodes.find((node) => node.id === "f7")?.description).toBe("API says: margin floor.");
    expect(graph.nodes.find((node) => node.id === "f1")?.description).toContain("tenant-scoped lead");
  });

  it("ignores API edges that are duplicates or point at unknown nodes", () => {
    const base = buildCatalogGraph();
    const merged = overlayStudio(base, {
      nodes: [],
      edges: [
        { source: "f1", target: "f2", label: "x" },
        { source: "zzz", target: "f2", label: "y" },
        { source: "f6", target: "f7", label: "new" },
      ],
    });
    expect(merged.edges.length).toBe(base.edges.length + 1);
    expect(merged.edges.at(-1)?.id).toBe("f6->f7");
  });

  it("derives live pulses from activity rows for agents and the flows they own", async () => {
    const pulses = await apiAdapter().getLivePulses();
    expect(pulses.map((pulse) => pulse.nodeId).sort()).toEqual(["agent-quoting", "f7"]);
    expect(pulses.every((pulse) => pulse.status === "attention")).toBe(true);
    expect(glowIntensity("attention", Date.parse(pulses[0].lastActivityAt), NOW)).toBeGreaterThan(0.9);
  });

  it("returns node activity and shares the graph request across calls", async () => {
    const adapter = apiAdapter();
    const activity = await adapter.getNodeActivity("f7");
    expect(activity).toMatchObject({ attentionCount: 1, errorCount: 0 });
    await adapter.getGraph();
    expect(vi.mocked(api)).toHaveBeenCalledTimes(1);
  });

  it("surfaces a failed studio load and retries on the next call", async () => {
    vi.mocked(api).mockReset();
    vi.mocked(api).mockRejectedValueOnce(new Error("down")).mockResolvedValue({ nodes: [], edges: [] });
    const adapter = new ApiFlowAdapter({ load: vi.fn().mockResolvedValue(dashboard) } as unknown as DashboardSource);
    await expect(adapter.getGraph()).rejects.toThrow("down");
    await expect(adapter.getGraph()).resolves.toBeTruthy();
  });
});

describe("MockFlowAdapter", () => {
  it("always has something glowing, including an error, at any moment", async () => {
    for (const offset of [0, 17_000, 41_000, 66_000, 95_000, 133_000]) {
      const adapter = new MockFlowAdapter(() => NOW + offset);
      const pulses = await adapter.getLivePulses();
      const live = pulses.filter((pulse) => glowIntensity(pulse.status, Date.parse(pulse.lastActivityAt), NOW + offset) > 0.2);
      expect(live.length).toBeGreaterThanOrEqual(3);
      expect(
        pulses.some((pulse) => pulse.status === "error" && glowIntensity("error", Date.parse(pulse.lastActivityAt), NOW + offset) > 0),
      ).toBe(true);
    }
  });

  it("only pulses nodes that exist in the graph", async () => {
    const adapter = new MockFlowAdapter(() => NOW);
    const ids = new Set((await adapter.getGraph()).nodes.map((node) => node.id));
    for (const pulse of await adapter.getLivePulses()) expect(ids.has(pulse.nodeId)).toBe(true);
  });

  it("returns deterministic recent runs", async () => {
    const adapter = new MockFlowAdapter(() => NOW);
    expect(await adapter.getNodeActivity("f4")).toEqual(await adapter.getNodeActivity("f4"));
  });
});
