import type { FleetUpdate } from "@/features/fleet/types";
import type { AgentMetric } from "@/features/metrics/types";
import { describe, expect, it } from "vitest";
import { activeLine, activityFeed } from "./activity";

const metric = {
  agentKey: "sales-lead-follow-up",
  displayName: "Sales Agent",
  sector: "Customer Service",
  status: "attention",
  tasksRun: 2,
  successRate: 1,
  errorRate: 0,
  latencyMs: 10,
  costUsd: 0,
  tokens: 0,
  handoffs: 0,
  escalations: 0,
  lastActivityAt: "2026-12-15T15:00:00.000Z",
} satisfies AgentMetric;

const update: FleetUpdate = {
  id: "u1",
  sector: "Customer Service",
  actorKind: "engineer",
  actorName: "Casey Nguyen",
  summary: "Changed the greeting",
  status: "ok",
  createdAt: "2026-12-15T14:00:00.000Z",
};

describe("agent hub activity", () => {
  it("keeps team changes and workflow runs in one feed", () => {
    const items = activityFeed([update], [{ id: "r1", name: "Lead capture", status: "succeeded", at: "2026-12-15T16:00:00.000Z" }]);
    expect(items.map((item) => item.kind)).toEqual(["workflow", "engineer"]);
    expect(items[1]?.who).toBe("Casey Nguyen");
    expect(items[0]?.action).toBe("Run finished");
  });

  it("names the agent that is not idle", () => {
    const line = activeLine([metric], [{ ...update, actorKind: "agent", actorName: "Sales Agent", summary: "Checking a quote" }]);
    expect(line.orb).toBe("sales");
    expect(line.text).toContain("Checking a quote");
    expect(activeLine([], []).text).toBe("Nothing is running");
  });
});
