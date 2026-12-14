import { describe, expect, it } from "vitest";
import { type CatalogNode, configFields, groupBySector, paletteItems } from "../view-model";

const nodes: CatalogNode[] = [
  { id: "F1", name: "Lead capture and routing", department: "Marketing", summary: "Capture", runnable: true, version: "1" },
  { id: "F2", name: "Speed-to-lead", department: "Sales", summary: "Reply", runnable: false, version: "0" },
];

describe("workflow palette", () => {
  it("enables only runnable nodes and marks the rest coming soon", () => {
    const items = paletteItems(nodes);
    expect(items.map((item) => item.badge)).toEqual(["Ready", "Coming soon"]);
    expect(items[0]?.enabled).toBe(true);
    expect(items[1]?.enabled).toBe(false);
  });

  it("groups the 23 flows by sector with Marketing before Finance", () => {
    const items = paletteItems([
      { id: "F11", name: "Collections", department: "Finance", summary: "", runnable: false, version: "0" },
      { id: "F1", name: "Lead capture", department: "Marketing", summary: "", runnable: true, version: "1" },
      { id: "F2", name: "Speed to lead", department: "Sales", summary: "", runnable: false, version: "0" },
    ]);
    expect(groupBySector(items).map((group) => group.sector)).toEqual(["Marketing", "Sales", "Finance"]);
  });

  it("reads config fields from the node schema", () => {
    const fields = configFields({
      properties: { tier_a_min: { type: "integer", default: 70 }, treat_call_source_as_live: { type: "boolean", default: true } },
    });
    expect(fields).toEqual([
      { key: "tier_a_min", type: "integer", label: "tier a min" },
      { key: "treat_call_source_as_live", type: "boolean", label: "treat call source as live" },
    ]);
  });
});
