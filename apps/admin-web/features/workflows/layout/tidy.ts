import dagre from "@dagrejs/dagre";
import type { SpecEdge, SpecNode } from "../spec/model";

/** Box used for spacing. It covers the square, the label, and the handles. */
const NODE_WIDTH = 168;
const NODE_HEIGHT = 156;

export function needsLayout(nodes: SpecNode[]): boolean {
  if (!nodes.length) return false;
  return nodes.every((node) => node.x === 0 && node.y === 0);
}

/** Left-to-right layers. The start sits at the left. Branches stack vertically. */
export function tidyPositions(nodes: SpecNode[], edges: SpecEdge[]): SpecNode[] {
  if (nodes.length < 2) return nodes;
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ rankdir: "LR", nodesep: 52, ranksep: 88, marginx: 40, marginy: 40 });
  for (const node of nodes) {
    graph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT });
  }
  const known = new Set(nodes.map((node) => node.id));
  for (const edge of edges) {
    if (known.has(edge.source) && known.has(edge.target)) graph.setEdge(edge.source, edge.target);
  }
  dagre.layout(graph);
  return nodes.map((node) => {
    const placed = graph.node(node.id);
    return {
      ...node,
      x: round(placed.x - NODE_WIDTH / 2),
      y: round(placed.y - NODE_HEIGHT / 2),
    };
  });
}

function round(value: number): number {
  return Math.round(value * 100) / 100;
}
