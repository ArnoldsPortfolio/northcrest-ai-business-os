import { describe, expect, it } from "vitest";
import { FLOW_IDS, buildCatalogGraph } from "../catalog";
import { COL_W, ROW_H, edgeControls, edgePorts, graphBounds, nodeSize, worldPosition } from "../layout";
import { validateGraph } from "../view-models";

const graph = buildCatalogGraph();

describe("flow catalog", () => {
  it("contains every frozen flow id F1 to F23 exactly once", () => {
    const expected = Array.from({ length: 23 }, (_, index) => `f${index + 1}`);
    expect([...FLOW_IDS].sort()).toEqual([...expected].sort());
    expect(graph.nodes.filter((node) => node.kind === "flow")).toHaveLength(23);
  });

  it("includes the ten agents and the database", () => {
    expect(graph.nodes.filter((node) => node.kind === "agent")).toHaveLength(10);
    expect(graph.nodes.some((node) => node.id === "db" && node.kind === "data")).toBe(true);
  });

  it("has no dangling or duplicate edges and no duplicate ids", () => {
    expect(validateGraph(graph)).toEqual([]);
    const ids = graph.edges.map((edge) => edge.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("never stacks two nodes on the same cell", () => {
    const cells = graph.nodes.map((node) => `${node.col.toFixed(2)}:${node.row}`);
    expect(new Set(cells).size).toBe(cells.length);
  });

  it("draws one owns edge per declared owner", () => {
    const owners = graph.nodes.filter((node) => node.ownerAgentId);
    const owns = graph.edges.filter((edge) => edge.label === "owns");
    expect(owns).toHaveLength(owners.length);
    for (const edge of owns) expect(graph.nodes.find((node) => node.id === edge.source)?.kind).toBe("agent");
  });
});

describe("layout", () => {
  it("places nodes on the grid", () => {
    expect(worldPosition({ col: 2, row: 3 })).toEqual({ x: 2 * COL_W, z: 3 * ROW_H });
  });

  it("gives every node room: neighbours on a row do not overlap", () => {
    const byRow = new Map<number, typeof graph.nodes>();
    for (const node of graph.nodes) byRow.set(node.row, [...(byRow.get(node.row) ?? []), node]);
    for (const nodes of byRow.values()) {
      const sorted = [...nodes].sort((a, b) => a.col - b.col);
      for (let i = 1; i < sorted.length; i++) {
        const gap = worldPosition(sorted[i]).x - worldPosition(sorted[i - 1]).x;
        const need = (nodeSize(sorted[i].kind).w + nodeSize(sorted[i - 1].kind).w) / 2;
        expect(gap).toBeGreaterThan(need);
      }
    }
  });

  it("bounds contain every node", () => {
    const box = graphBounds(graph.nodes);
    for (const node of graph.nodes) {
      const at = worldPosition(node);
      expect(at.x).toBeGreaterThan(box.minX);
      expect(at.x).toBeLessThan(box.maxX);
      expect(at.z).toBeGreaterThan(box.minZ);
      expect(at.z).toBeLessThan(box.maxZ);
    }
  });

  it("routes forward edges right to left and loop-backs over the top", () => {
    const get = (id: string) => graph.nodes.find((node) => node.id === id) as (typeof graph.nodes)[number];
    const forward = edgePorts(get("f1"), get("f2"));
    expect(forward.from.nx).toBe(1);
    expect(forward.to.nx).toBe(-1);
    const loop = edgePorts(get("f14"), get("f1"));
    expect(loop.from.nz).toBe(-1);
    expect(loop.to.nz).toBe(-1);
    const [c1, c2] = edgeControls(forward.from, forward.to);
    expect(c1.x).toBeGreaterThan(forward.from.x);
    expect(c2.x).toBeLessThan(forward.to.x);
  });
});
