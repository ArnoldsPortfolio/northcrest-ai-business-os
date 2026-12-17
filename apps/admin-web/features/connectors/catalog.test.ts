import { describe, expect, it } from "vitest";
import { CATEGORIES, CONNECTORS, filterConnectors } from "./catalog";

describe("connector catalog", () => {
  it("has unique ids and every connector sits in a known category", () => {
    expect(new Set(CONNECTORS.map((item) => item.id)).size).toBe(CONNECTORS.length);
    for (const item of CONNECTORS) expect(CATEGORIES).toContain(item.category);
  });

  it("searches by name, category and what it unlocks", () => {
    expect(filterConnectors("hubspot").map((item) => item.id)).toEqual(["hubspot"]);
    expect(filterConnectors("TRANSCRIPTS").length).toBeGreaterThan(1);
    expect(filterConnectors("  ")).toHaveLength(CONNECTORS.length);
    expect(filterConnectors("zzzz")).toEqual([]);
  });
});
