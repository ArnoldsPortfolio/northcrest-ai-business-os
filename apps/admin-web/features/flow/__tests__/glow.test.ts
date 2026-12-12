import type { FleetUpdate } from "@/features/fleet/types";
import { describe, expect, it } from "vitest";
import { buildCatalogGraph } from "../catalog";
import { ERROR_FADE_MS, GLOW_FADE_MS, glowColor, glowIntensity, nodeStatus } from "../glow";
import { PulseStore } from "../pulse-store";
import { activityForNode, pulsesFromActivity } from "../pulses";

const NOW = Date.parse("2026-06-10T12:00:00Z");
const ago = (ms: number) => new Date(NOW - ms).toISOString();

describe("glow intensity", () => {
  it("is full now, half at 45s, and gone by 90s", () => {
    expect(glowIntensity("ok", NOW, NOW)).toBe(1);
    expect(glowIntensity("ok", NOW - 45_000, NOW)).toBeCloseTo(0.5);
    expect(glowIntensity("ok", NOW - GLOW_FADE_MS, NOW)).toBe(0);
    expect(glowIntensity("ok", NOW - 10 * GLOW_FADE_MS, NOW)).toBe(0);
  });

  it("holds errors longer and ignores unparseable times", () => {
    expect(glowIntensity("error", NOW - GLOW_FADE_MS, NOW)).toBeGreaterThan(0.5);
    expect(glowIntensity("error", NOW - ERROR_FADE_MS, NOW)).toBe(0);
    expect(glowIntensity("ok", Number.NaN, NOW)).toBe(0);
  });

  it("turns red for errors, amber for attention, and falls back to ok once faded", () => {
    expect(glowColor("error", "indigo")).toBe("#f87171");
    expect(glowColor("attention", "teal")).toBe("#fbbf24");
    expect(glowColor("ok", "teal")).toBe("#2dd4bf");
    expect(nodeStatus("error", 0)).toBe("ok");
    expect(nodeStatus("error", 0.4)).toBe("error");
  });
});

describe("PulseStore", () => {
  it("reports intensity and notifies only when a status changes", () => {
    const store = new PulseStore(() => NOW);
    let calls = 0;
    store.subscribe(() => {
      calls += 1;
    });
    store.update([{ nodeId: "f4", status: "ok", lastActivityAt: ago(0), count: 1 }]);
    expect(calls).toBe(0);
    store.update([{ nodeId: "f4", status: "error", lastActivityAt: ago(1000), count: 2 }]);
    expect(calls).toBe(1);
    expect(store.statusOf("f4")).toBe("error");
    expect(store.intensity("f4")).toBeGreaterThan(0.9);
    expect(store.intensity("unknown")).toBe(0);
  });

  it("lets a fade end through refresh", () => {
    let now = NOW;
    const store = new PulseStore(() => now);
    store.update([{ nodeId: "f4", status: "attention", lastActivityAt: ago(0), count: 1 }]);
    expect(store.statusOf("f4")).toBe("attention");
    now += GLOW_FADE_MS + 1;
    store.refresh();
    expect(store.statusOf("f4")).toBe("ok");
    expect(store.activeCount()).toBe(0);
  });

  it("lights an edge from either end and shows the worst status", () => {
    const store = new PulseStore(() => NOW);
    store.update([
      { nodeId: "f4", status: "ok", lastActivityAt: ago(0), count: 1 },
      { nodeId: "f5", status: "error", lastActivityAt: ago(0), count: 1 },
    ]);
    expect(store.edgeIntensity("f4", "f9")).toBe(1);
    expect(store.edgeIntensity("f1", "f2")).toBe(0);
    expect(store.edgeStatus("f4", "f5")).toBe("error");
  });
});

describe("pulses from agent_activity rows", () => {
  const graph = buildCatalogGraph();
  const row = (over: Partial<FleetUpdate>): FleetUpdate => ({
    id: "r",
    sector: "Sales",
    actorKind: "agent",
    actorName: "Qualification",
    summary: "s",
    status: "ok",
    createdAt: ago(5000),
    ...over,
  });

  it("pulses the agent and the flows it owns", () => {
    const ids = pulsesFromActivity([row({})], graph).map((pulse) => pulse.nodeId);
    expect(ids).toContain("agent-qualification");
    expect(ids).toContain("f4");
  });

  it("ignores engineers and unknown actors", () => {
    expect(pulsesFromActivity([row({ actorKind: "engineer", actorName: "Casey Nguyen" }), row({ actorName: "Nobody" })], graph)).toEqual(
      [],
    );
  });

  it("lets the newest row decide, so a later success clears an error", () => {
    const rows = [row({ id: "old", status: "error", createdAt: ago(60_000) }), row({ id: "new", status: "ok", createdAt: ago(1000) })];
    const pulse = pulsesFromActivity(rows, graph).find((item) => item.nodeId === "agent-qualification");
    expect(pulse).toMatchObject({ status: "ok", count: 2 });
  });

  it("builds node activity with counts and newest-first runs", () => {
    const rows = [
      row({ id: "a", status: "error", createdAt: ago(9000) }),
      row({ id: "b", status: "attention", createdAt: ago(1000) }),
      row({ id: "c", actorName: "Quoting" }),
    ];
    const activity = activityForNode("f4", rows, graph);
    expect(activity.recentRuns.map((run) => run.id)).toEqual(["b", "a"]);
    expect(activity).toMatchObject({ errorCount: 1, attentionCount: 1 });
    expect(activityForNode("f6", rows, graph).recentRuns).toEqual([]);
  });
});
