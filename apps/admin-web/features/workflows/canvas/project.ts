import type { Edge, Node } from "@xyflow/react";
import type { GraphNodeData } from "../components/GraphNode";
import { kindLabel, liveMark, ownerTitle } from "../plain-labels";
import type { SpecEdge, SpecNode } from "../spec/model";

export const NODE_WIDTH = 168;
export const NODE_HEIGHT = 180;

type FlowNode = Node<GraphNodeData, "graph">;

/** Rebuild the canvas nodes from the spec without dropping measured boxes. */
export function projectFlow(
  current: FlowNode[],
  spec: SpecNode[],
  issues: Map<string, string>,
  outgoing: Set<string>,
  onAdd: (id: string) => void,
  options?: { marks?: Record<string, string>; allowAdd?: boolean; technical?: boolean },
): FlowNode[] {
  const previous = new Map(current.map((node) => [node.id, node]));
  return spec.map((node) => {
    const kept = previous.get(node.id);
    return {
      id: node.id,
      type: "graph",
      position: { x: node.x, y: node.y },
      measured: kept?.measured,
      width: kept?.width,
      height: kept?.height,
      selected: kept?.selected,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      data: {
        title: ownerTitle(node.title, options?.technical === true),
        subtitle: options?.technical ? (node.kind === "flow" ? node.node_key : node.kind) : kindLabel(node.kind),
        kind: node.kind,
        issue: issues.get(node.id) ?? "",
        live: liveMark(node.id, node.node_key, options?.marks),
        showAdd: options?.allowAdd !== false && !outgoing.has(node.id),
        onAdd,
      },
    };
  });
}

export function projectEdges(edges: SpecEdge[]): Edge[] {
  return edges.map((edge) => ({
    id: `${edge.source}-${edge.target}-${edge.label}`,
    source: edge.source,
    target: edge.target,
    label: edge.label || undefined,
  }));
}
