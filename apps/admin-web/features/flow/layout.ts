import type { FlowNode, FlowNodeKind } from "./types";

export const COL_W = 2.85;
export const ROW_H = 2.0;
/** DOM pixels per world unit at 100% zoom. Cards are drawn in CSS pixels and sized in world units from this. */
export const NOMINAL_PX_PER_UNIT = 66;

export type Vec2 = { x: number; z: number };
export type Bounds = { minX: number; maxX: number; minZ: number; maxZ: number };
export type Port = Vec2 & { nx: number; nz: number };

const CARD_PX: Record<FlowNodeKind, { w: number; h: number }> = {
  flow: { w: 156, h: 58 },
  agent: { w: 150, h: 52 },
  data: { w: 156, h: 58 },
};

export function nodeSize(kind: FlowNodeKind): { w: number; h: number } {
  const px = CARD_PX[kind];
  return { w: px.w / NOMINAL_PX_PER_UNIT, h: px.h / NOMINAL_PX_PER_UNIT };
}

export function worldPosition(node: Pick<FlowNode, "col" | "row">): Vec2 {
  return { x: node.col * COL_W, z: node.row * ROW_H };
}

/** `left` adds extra room on the left edge for the lane labels. */
export function graphBounds(nodes: FlowNode[], margin: { x: number; z: number; left?: number } = { x: 0.7, z: 0.8, left: 1.9 }): Bounds {
  const start: Bounds = {
    minX: Number.POSITIVE_INFINITY,
    maxX: Number.NEGATIVE_INFINITY,
    minZ: Number.POSITIVE_INFINITY,
    maxZ: Number.NEGATIVE_INFINITY,
  };
  return nodes.reduce((box, node) => {
    const at = worldPosition(node);
    const size = nodeSize(node.kind);
    return {
      minX: Math.min(box.minX, at.x - size.w / 2 - margin.x - (margin.left ?? 0)),
      maxX: Math.max(box.maxX, at.x + size.w / 2 + margin.x),
      minZ: Math.min(box.minZ, at.z - size.h / 2 - margin.z),
      maxZ: Math.max(box.maxZ, at.z + size.h / 2 + margin.z),
    };
  }, start);
}

export function boundsCenter(bounds: Bounds): Vec2 {
  return { x: (bounds.minX + bounds.maxX) / 2, z: (bounds.minZ + bounds.maxZ) / 2 };
}

type Placed = { at: Vec2; w: number; h: number };

function placed(node: FlowNode): Placed {
  const size = nodeSize(node.kind);
  return { at: worldPosition(node), w: size.w, h: size.h };
}

function sidePort(item: Placed, side: "left" | "right" | "top" | "bottom"): Port {
  const { at, w, h } = item;
  if (side === "right") return { x: at.x + w / 2, z: at.z, nx: 1, nz: 0 };
  if (side === "left") return { x: at.x - w / 2, z: at.z, nx: -1, nz: 0 };
  if (side === "bottom") return { x: at.x, z: at.z + h / 2, nx: 0, nz: 1 };
  return { x: at.x, z: at.z - h / 2, nx: 0, nz: -1 };
}

/**
 * n8n-style routing. Forward edges leave the right side and enter the left side.
 * Everything else uses the top and bottom so a loop-back never cuts through its own row.
 */
export function edgePorts(source: FlowNode, target: FlowNode): { from: Port; to: Port } {
  const a = placed(source);
  const b = placed(target);
  const dx = b.at.x - a.at.x;
  const dz = b.at.z - a.at.z;
  const reach = (a.w + b.w) / 2;
  if (dx > reach * 0.7) return { from: sidePort(a, "right"), to: sidePort(b, "left") };
  if (Math.abs(dz) < 0.5) return { from: sidePort(a, "top"), to: sidePort(b, "top") };
  if (dz > 0) return { from: sidePort(a, "bottom"), to: sidePort(b, "top") };
  return { from: sidePort(a, "top"), to: sidePort(b, "bottom") };
}

/** Cubic bezier control points that leave and enter along the port normals. */
export function edgeControls(from: Port, to: Port): [Vec2, Vec2] {
  const distance = Math.hypot(to.x - from.x, to.z - from.z);
  const reach = Math.min(3, Math.max(0.9, distance * 0.42));
  return [
    { x: from.x + from.nx * reach, z: from.z + from.nz * reach },
    { x: to.x + to.nx * reach, z: to.z + to.nz * reach },
  ];
}
