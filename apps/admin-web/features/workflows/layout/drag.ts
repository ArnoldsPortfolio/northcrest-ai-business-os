import { type Node, type NodeChange, applyNodeChanges } from "@xyflow/react";

export type DragCommit = { id: string; x: number; y: number };

/**
 * Apply a React Flow change without rebuilding untouched nodes.
 * Positions are committed only when the pointer is released.
 */
export function applyCanvasChanges<T extends Node>(nodes: T[], changes: NodeChange[]): { nodes: T[]; commit: DragCommit[] } {
  return {
    nodes: applyNodeChanges(changes, nodes) as T[],
    commit: commits(changes),
  };
}

function commits(changes: NodeChange[]): DragCommit[] {
  const ended: DragCommit[] = [];
  for (const change of changes) {
    if (change.type !== "position" || change.dragging !== false || !change.position) continue;
    ended.push({ id: change.id, x: change.position.x, y: change.position.y });
  }
  return ended;
}
