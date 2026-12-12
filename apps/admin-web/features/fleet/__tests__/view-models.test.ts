import { describe, expect, it } from "vitest";
import { MockFleetAdapter } from "../adapters/mock-fleet-adapter";
import type { FleetUpdate } from "../types";
import { engineerUpdates, groupBySector, summarizeEngineers, toNotifications } from "../view-models";

const NOW = Date.parse("2026-06-10T12:00:00Z");
const update = (over: Partial<FleetUpdate>): FleetUpdate => ({
  id: "1",
  sector: "Sales",
  actorKind: "agent",
  actorName: "Quoting",
  summary: "s",
  status: "ok",
  createdAt: "2026-06-10T11:00:00Z",
  ...over,
});

describe("fleet view models", () => {
  it("always returns the five sectors and flags attention", () => {
    const groups = groupBySector([update({ status: "attention" }), update({ id: "2", sector: "Finance" })]);
    expect(groups.map((group) => group.sector)).toHaveLength(5);
    expect(groups.find((group) => group.sector === "Sales")?.needsAttention).toBe(true);
    expect(groups.find((group) => group.sector === "Finance")?.needsAttention).toBe(false);
    expect(groups.find((group) => group.sector === "Marketing")?.updates).toEqual([]);
  });

  it("keeps engineer updates newest first", () => {
    const rows = engineerUpdates([
      update({ id: "a", actorKind: "engineer", createdAt: "2026-06-10T09:00:00Z" }),
      update({ id: "b", actorKind: "engineer", createdAt: "2026-06-10T10:00:00Z" }),
      update({ id: "c", actorKind: "agent" }),
    ]);
    expect(rows.map((row) => row.id)).toEqual(["b", "a"]);
  });

  it("summarizes each engineer once with sectors and the latest line", () => {
    const [casey] = summarizeEngineers([
      update({
        id: "a",
        actorKind: "engineer",
        actorName: "Casey Nguyen",
        sector: "Marketing",
        summary: "old",
        createdAt: "2026-06-10T08:00:00Z",
      }),
      update({
        id: "b",
        actorKind: "engineer",
        actorName: "Casey Nguyen",
        sector: "Sales",
        summary: "new",
        createdAt: "2026-06-10T10:00:00Z",
      }),
    ]);
    expect(casey).toMatchObject({ name: "Casey Nguyen", updateCount: 2, lastSummary: "new" });
    expect(casey.sectors).toEqual(["Sales", "Marketing"]);
  });

  it("turns only non-ok rows into notifications, errors marked bad", () => {
    const items = toNotifications([
      update({ id: "ok" }),
      update({ id: "warn", status: "attention", createdAt: "2026-06-10T10:00:00Z" }),
      update({ id: "bad", status: "error", createdAt: "2026-06-10T11:30:00Z" }),
    ]);
    expect(items.map((item) => [item.id, item.tone])).toEqual([
      ["bad", "bad"],
      ["warn", "warn"],
    ]);
  });
});

describe("MockFleetAdapter", () => {
  it("returns recent, ordered, fictional rows covering all sectors and both actor kinds", async () => {
    const rows = await new MockFleetAdapter(() => NOW).getUpdates();
    expect(new Set(rows.map((row) => row.sector)).size).toBe(5);
    expect(new Set(rows.map((row) => row.actorKind))).toEqual(new Set(["agent", "engineer"]));
    expect(rows.every((row) => Date.parse(row.createdAt) < NOW)).toBe(true);
  });
});
