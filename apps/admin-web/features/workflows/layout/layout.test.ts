import type { Node } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import { MANUAL_POLICY, type SpecNode } from "../spec/model";
import { applyCanvasChanges } from "./drag";
import { needsLayout, tidyPositions } from "./tidy";

function step(id: string, x = 0, y = 0): SpecNode {
  return { id, node_key: id, kind: id === "s" ? "start" : "action", title: id, config: {}, policy: { ...MANUAL_POLICY }, x, y };
}

describe("tidy layout", () => {
  it("lays a chain left to right and stacks a decision's branches", () => {
    const nodes = [step("s"), step("n1"), step("d1", 0, 0), step("yes"), step("no")];
    nodes[2] = { ...nodes[2], kind: "decision" };
    const edges = [
      { source: "s", target: "n1", label: "" },
      { source: "n1", target: "d1", label: "" },
      { source: "d1", target: "yes", label: "Yes" },
      { source: "d1", target: "no", label: "No" },
    ];
    const laid = tidyPositions(nodes, edges);
    const at = Object.fromEntries(laid.map((node) => [node.id, node]));
    expect(at.s.x).toBeLessThan(at.n1.x);
    expect(at.n1.x).toBeLessThan(at.d1.x);
    expect(at.d1.x).toBeLessThan(at.yes.x);
    expect(at.d1.x).toBeLessThan(at.no.x);
    expect(at.yes.y).not.toBe(at.no.y);
    expect(overlaps(laid)).toBe(false);
  });

  it("treats an all-zero spec as unsaved positions", () => {
    expect(needsLayout([step("s"), step("n1")])).toBe(true);
    expect(needsLayout([step("s", 12, 4)])).toBe(false);
  });
});

describe("drag changes", () => {
  it("keeps the other node mounted and visible while one node moves", () => {
    const resting = { id: "b", position: { x: 200, y: 40 }, measured: { width: 108, height: 140 }, data: { title: "Stay" } } as Node;
    const moving = { id: "a", position: { x: 0, y: 40 }, measured: { width: 108, height: 140 }, data: { title: "Move" } } as Node;
    const frame = applyCanvasChanges([moving, resting], [{ id: "a", type: "position", dragging: true, position: { x: 24, y: 40 } }]);
    expect(frame.commit).toEqual([]);
    expect(frame.nodes[1]).toBe(resting);
    expect(frame.nodes[1]?.measured).toEqual({ width: 108, height: 140 });
    expect(frame.nodes[0]?.measured?.width).toBe(108);
    const dropped = applyCanvasChanges(frame.nodes, [{ id: "a", type: "position", dragging: false, position: { x: 48, y: 40 } }]);
    expect(dropped.commit).toEqual([{ id: "a", x: 48, y: 40 }]);
    expect(dropped.nodes.find((node) => node.id === "b")?.measured).toEqual({ width: 108, height: 140 });
  });
});

function overlaps(nodes: SpecNode[]): boolean {
  for (let left = 0; left < nodes.length; left += 1) {
    for (let right = left + 1; right < nodes.length; right += 1) {
      const a = nodes[left];
      const b = nodes[right];
      if (!a || !b) continue;
      const separated = a.x + 160 <= b.x || b.x + 160 <= a.x || a.y + 140 <= b.y || b.y + 140 <= a.y;
      if (!separated) return true;
    }
  }
  return false;
}
